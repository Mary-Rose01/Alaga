from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.seniors.models import SeniorAssignment, SeniorCitizen
from apps.visits.models import HealthVisit

User = get_user_model()

STRONG = 'Str0ng!Passw0rd#2026'


def make_senior(**kw):
    defaults = dict(
        first_name='Lourdes', last_name='Reyes', birth_date=date(1950, 5, 10),
        sex='F', barangay='San Roque', city_municipality='Danao City', status='Active',
    )
    defaults.update(kw)
    return SeniorCitizen.objects.create(**defaults)


class SelfRegistrationTests(TestCase):
    def post(self, **over):
        data = {
            'username': 'QA_TEST_new', 'email': 'new@example.com',
            'contact_number': '09171234567', 'password': STRONG, 'confirm_password': STRONG,
        }
        data.update(over)
        return self.client.post(reverse('register'), data)

    def test_signup_creates_unapproved_bhw_even_if_role_is_forged(self):
        resp = self.post(role='MHO', is_staff='on', is_superuser='on')
        self.assertEqual(resp.status_code, 302)
        user = User.objects.get(username='QA_TEST_new')
        self.assertEqual(user.role, 'BHW')
        self.assertFalse(user.is_approved)
        self.assertFalse(user.is_staff or user.is_superuser)

    def test_weak_password_rejected(self):
        self.post(password='1', confirm_password='1')
        self.assertFalse(User.objects.filter(username='QA_TEST_new').exists())

    def test_duplicate_email_case_insensitive_rejected(self):
        User.objects.create_user('existing', email='New@Example.com', password=STRONG)
        self.post()
        self.assertFalse(User.objects.filter(username='QA_TEST_new').exists())

    def test_invalid_phone_rejected_and_normalized(self):
        self.post(contact_number='abcde')
        self.assertFalse(User.objects.filter(username='QA_TEST_new').exists())
        self.post(contact_number='+639171234567')
        self.assertEqual(User.objects.get(username='QA_TEST_new').contact_number, '09171234567')

    def test_unapproved_user_sees_basic_home_but_no_data(self):
        make_senior()
        self.post()
        resp = self.client.get(reverse('home'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'pending approval')
        for name in ('senior_list', 'visit_log', 'reports', 'health_alerts', 'overdue_visits'):
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302, name)
            self.assertEqual(r['Location'], reverse('home'), name)
        self.assertEqual(self.client.get(reverse('bhw_workload')).status_code, 403)


class ApprovalWorkflowTests(TestCase):
    def setUp(self):
        self.mho = User.objects.create_user('mho', password=STRONG, role='MHO')
        self.pending = User.objects.create_user('pend', password=STRONG, role='BHW', is_approved=False)

    def test_mho_can_approve(self):
        self.client.force_login(self.mho)
        self.client.post(reverse('account_decision', args=[self.pending.pk]), {'decision': 'approve'})
        self.pending.refresh_from_db()
        self.assertTrue(self.pending.is_approved)
        self.assertEqual(self.pending.approved_by, self.mho)

    def test_mho_can_reject(self):
        self.client.force_login(self.mho)
        self.client.post(reverse('account_decision', args=[self.pending.pk]), {'decision': 'reject'})
        self.pending.refresh_from_db()
        self.assertFalse(self.pending.is_active)

    def test_bhw_and_unapproved_cannot_approve(self):
        other = User.objects.create_user('bhw', password=STRONG, role='BHW')
        for u in (other, self.pending):
            self.client.force_login(u)
            r = self.client.post(reverse('account_decision', args=[self.pending.pk]), {'decision': 'approve'})
            self.assertEqual(r.status_code, 403)
        self.pending.refresh_from_db()
        self.assertFalse(self.pending.is_approved)

    def test_unapproved_mho_has_no_admin_rights(self):
        rogue = User.objects.create_user('rogue', password=STRONG, role='MHO', is_approved=False)
        self.client.force_login(rogue)
        self.assertEqual(self.client.get(reverse('pending_accounts')).status_code, 403)

    def test_decision_requires_post(self):
        self.client.force_login(self.mho)
        self.assertEqual(self.client.get(reverse('account_decision', args=[self.pending.pk])).status_code, 405)


class AuthorizationTests(TestCase):
    def setUp(self):
        self.mho = User.objects.create_user('mho', password=STRONG, role='MHO')
        self.bhw1 = User.objects.create_user('bhw1', password=STRONG, role='BHW')
        self.bhw2 = User.objects.create_user('bhw2', password=STRONG, role='BHW')
        self.other = User.objects.create_user('other', password=STRONG, role='OTHER')
        self.s1 = make_senior(first_name='One', barangay='Alpha')
        self.s2 = make_senior(first_name='Two', barangay='Beta')
        self.dead = make_senior(first_name='Dead', barangay='Gamma', date_of_death=date(2025, 1, 1), status='Deceased')
        SeniorAssignment.objects.create(senior=self.s1, worker=self.bhw1, assigned_by=self.mho)
        SeniorAssignment.objects.create(senior=self.s2, worker=self.bhw2, assigned_by=self.mho)

    def test_unknown_role_denied_everywhere(self):
        self.client.force_login(self.other)
        for name in ('home', 'reports', 'senior_list', 'visit_log', 'health_alerts', 'overdue_visits'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)

    def test_reports_scoped_for_bhw_and_exclude_inactive(self):
        self.client.force_login(self.bhw1)
        self.assertEqual(self.client.get(reverse('reports')).context['total_seniors'], 1)
        self.client.force_login(self.mho)
        ctx = self.client.get(reverse('reports')).context
        self.assertEqual(ctx['total_seniors'], 2)
        self.assertEqual(ctx['inactive_seniors'], 1)

    def test_barangay_dropdown_scoped(self):
        self.client.force_login(self.bhw1)
        self.assertEqual(list(self.client.get(reverse('senior_list')).context['barangays']), ['Alpha'])

    def test_cannot_assign_deceased_senior(self):
        self.client.force_login(self.mho)
        self.client.post(reverse('bhw_workload'), {'senior_id': self.dead.pk, 'worker_id': self.bhw1.pk})
        self.assertFalse(SeniorAssignment.objects.filter(senior=self.dead).exists())

    def test_cannot_assign_to_unapproved_worker(self):
        pend = User.objects.create_user('pend', password=STRONG, role='BHW', is_approved=False)
        self.client.force_login(self.mho)
        self.client.post(reverse('bhw_workload'), {'senior_id': self.s1.pk, 'worker_id': pend.pk})
        self.assertFalse(SeniorAssignment.objects.filter(worker=pend).exists())

    def test_overdue_days_clamped(self):
        self.client.force_login(self.mho)
        for val in ('9999999999', '-5', 'abc', '0'):
            self.assertEqual(self.client.get(reverse('overdue_visits') + f'?days={val}').status_code, 200, val)

    def test_sql_not_rendered(self):
        self.client.force_login(self.mho)
        for name in ('visit_log', 'overdue_visits'):
            html = self.client.get(reverse(name)).content.decode()
            self.assertNotIn('SELECT', html)
            self.assertNotIn('Generated SQL', html)


class DashboardTests(TestCase):
    def setUp(self):
        self.mho = User.objects.create_user('mho', password=STRONG, role='MHO')
        self.bhw = User.objects.create_user('bhw', password=STRONG, role='BHW')
        self.bhw2 = User.objects.create_user('bhw2', password=STRONG, role='BHW')
        self.s1 = make_senior(first_name='A', barangay='Alpha')
        self.s2 = make_senior(first_name='B', barangay='Alpha')
        self.s3 = make_senior(first_name='C', barangay='Beta')
        SeniorAssignment.objects.create(senior=self.s1, worker=self.bhw, assigned_by=self.mho)
        SeniorAssignment.objects.create(senior=self.s2, worker=self.bhw2, assigned_by=self.mho)
        SeniorAssignment.objects.create(senior=self.s3, worker=self.bhw2, assigned_by=self.mho)
        now = timezone.now()
        # Old critical visit superseded by a newer normal one -> must not need attention.
        HealthVisit.objects.create(senior=self.s1, worker=self.bhw, visited_at=now - timedelta(days=20),
                                   alert_level='Critical', follow_up_date=date.today() - timedelta(days=10))
        HealthVisit.objects.create(senior=self.s1, worker=self.bhw, visited_at=now - timedelta(days=1))
        HealthVisit.objects.create(senior=self.s2, worker=self.bhw2, visited_at=now - timedelta(days=2),
                                   alert_level='Critical', alert_reasons='High BP',
                                   follow_up_date=date.today() - timedelta(days=1))

    def test_mho_metrics(self):
        self.client.force_login(self.mho)
        ctx = self.client.get(reverse('home')).context
        self.assertEqual(ctx['total_seniors'], 3)
        self.assertEqual(ctx['active_bhws'], 2)
        self.assertEqual(ctx['overdue_followups'], 1)
        self.assertEqual([s.first_name for s in ctx['attention_seniors']], ['B'])
        self.assertEqual(len(ctx['recent_visits']), 3)
        self.assertEqual(ctx['barangay_data'][0]['barangay'], 'Alpha')
        self.assertEqual(ctx['barangay_data'][0]['pct'], 100)

    def test_bhw_only_sees_own_data(self):
        self.client.force_login(self.bhw)
        ctx = self.client.get(reverse('home')).context
        self.assertEqual(ctx['total_seniors'], 1)
        self.assertEqual(ctx['overdue_followups'], 0)
        self.assertEqual(ctx['attention_seniors'], [])
        self.assertNotIn('active_bhws', ctx)

    def test_renders_numbers_not_dashes(self):
        self.client.force_login(self.mho)
        self.assertContains(self.client.get(reverse('home')), 'High BP')
