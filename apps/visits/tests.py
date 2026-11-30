from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import AuditLog
from apps.seniors.models import SeniorAssignment, SeniorCitizen
from apps.visits.models import HealthVisit

User = get_user_model()
STRONG = 'Str0ng!Passw0rd#2026'


class Phase4To6Tests(TestCase):
    def setUp(self):
        self.super_mho = User.objects.create_user(
            'super_mho', password=STRONG, role='MHO', is_superuser=True, is_staff=True
        )
        self.mho = User.objects.create_user('mho', password=STRONG, role='MHO')
        self.bhw1 = User.objects.create_user('bhw1', password=STRONG, role='BHW')
        self.bhw2 = User.objects.create_user('bhw2', password=STRONG, role='BHW')

        self.senior = SeniorCitizen.objects.create(
            first_name='Lourdes', last_name='Reyes', birth_date=date(1950, 5, 10),
            sex='F', barangay='San Roque', city_municipality='Danao City', status='Active',
            registered_by=self.bhw1,
        )
        SeniorAssignment.objects.create(senior=self.senior, worker=self.bhw1, assigned_by=self.mho, is_primary=True)

        self.visit = HealthVisit.objects.create(
            senior=self.senior, worker=self.bhw1,
            visited_at=timezone.now() - timedelta(days=2),
            visit_type='Routine', visit_location='Home',
            systolic_bp=120, diastolic_bp=80, pain_score=1,
        )

    # ── HealthVisit DB CheckConstraints ───────────────────────────────────
    def test_visit_db_check_constraints_reject_impossible_vitals(self):
        for bad in (
            dict(systolic_bp=-50),
            dict(systolic_bp=100, diastolic_bp=120),
            dict(oxygen_saturation=150),
            dict(pain_score=99),
        ):
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    HealthVisit.objects.create(
                        senior=self.senior, worker=self.bhw1, visited_at=timezone.now(), **bad
                    )

    # ── AuditLog multiple entries per user ────────────────────────────────
    def test_audit_log_allows_multiple_entries_per_user(self):
        AuditLog.objects.create(actor=self.mho, username=self.mho.username, action='a1')
        AuditLog.objects.create(actor=self.mho, username=self.mho.username, action='a2')
        self.assertEqual(AuditLog.objects.filter(username=self.mho.username).count(), 2)

    # ── Visit Create / Edit / Archive / 10-Year Delete ────────────────────
    def test_visit_create_auto_alerts_and_idor(self):
        url = reverse('visit_create', args=[self.senior.pk])
        # Unassigned BHW -> 404
        self.client.force_login(self.bhw2)
        self.assertEqual(self.client.get(url).status_code, 404)

        # Assigned BHW -> creates visit + Critical alert + AuditLog
        self.client.force_login(self.bhw1)
        resp = self.client.post(url, {
            'visited_at': (timezone.now() - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M'),
            'visit_type': 'Emergency',
            'visit_location': 'Home',
            'systolic_bp': 170,
            'diastolic_bp': 105,
            'pain_score': 8,
        })
        self.assertEqual(resp.status_code, 302)
        created = HealthVisit.objects.exclude(pk=self.visit.pk).first()
        self.assertEqual(created.alert_level, 'Critical')
        self.assertTrue(AuditLog.objects.filter(action='visit.create', target_id=str(created.pk)).exists())

    def test_visit_edit_optimistic_locking(self):
        self.client.force_login(self.bhw1)
        url = reverse('visit_edit', args=[self.visit.pk])
        stale_token = (self.visit.updated_at - timedelta(seconds=30)).isoformat()
        resp = self.client.post(url, {
            'visited_at': self.visit.visited_at.strftime('%Y-%m-%dT%H:%M'),
            'visit_type': 'Follow-up',
            'systolic_bp': 130,
            'diastolic_bp': 85,
            'updated_at_token': stale_token,
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'modified by another user')

    def test_visit_archive_and_ten_year_permanent_delete(self):
        # BHW cannot archive
        self.client.force_login(self.bhw1)
        self.assertEqual(self.client.post(reverse('visit_archive', args=[self.visit.pk])).status_code, 403)

        # MHO archives visit
        self.client.force_login(self.mho)
        self.assertEqual(self.client.post(reverse('visit_archive', args=[self.visit.pk])).status_code, 302)
        self.visit.refresh_from_db()
        self.assertIsNotNone(self.visit.archived_at)

        # Regular MHO cannot permanently delete (403)
        del_url = reverse('visit_permanent_delete', args=[self.visit.pk])
        self.assertEqual(self.client.post(del_url).status_code, 403)

        # Superuser MHO blocked before 10 years
        self.client.force_login(self.super_mho)
        self.client.post(del_url)
        self.assertTrue(HealthVisit.objects.filter(pk=self.visit.pk).exists())

        # After 10 years archived -> allowed + audit logged
        HealthVisit.objects.filter(pk=self.visit.pk).update(
            archived_at=timezone.now() - timedelta(days=365 * 10 + 2)
        )
        self.client.post(del_url)
        self.assertFalse(HealthVisit.objects.filter(pk=self.visit.pk).exists())
        self.assertTrue(AuditLog.objects.filter(action='visit.permanent_delete').exists())

    # ── Senior Edit / Archive / Deceased / 10-Year Delete / Validation ────
    def test_senior_edit_archive_deceased_and_ten_year_delete(self):
        self.client.force_login(self.mho)
        # Edit
        resp = self.client.post(reverse('senior_edit', args=[self.senior.pk]), {
            'first_name': 'Lourdes', 'last_name': 'Reyes-Cruz', 'birth_date': '1950-05-10',
            'sex': 'F', 'barangay': 'San Roque', 'contact_number': '+639171234567',
            'updated_at_token': self.senior.updated_at.isoformat(),
        })
        self.assertEqual(resp.status_code, 302)
        self.senior.refresh_from_db()
        self.assertEqual(self.senior.last_name, 'Reyes-Cruz')
        self.assertEqual(self.senior.contact_number, '09171234567')

        # Archive closes active assignment
        self.client.post(reverse('senior_archive', args=[self.senior.pk]))
        self.senior.refresh_from_db()
        self.assertTrue(self.senior.is_archived)
        self.assertFalse(SeniorAssignment.objects.filter(senior=self.senior, unassigned_at__isnull=True).exists())

        # Permanent delete blocked before 10 years, allowed after 10 years for superuser MHO
        del_url = reverse('senior_permanent_delete', args=[self.senior.pk])
        self.assertEqual(self.client.post(del_url).status_code, 403)
        self.client.force_login(self.super_mho)
        self.client.post(del_url)
        self.assertTrue(SeniorCitizen.objects.filter(pk=self.senior.pk).exists())

        SeniorCitizen.objects.filter(pk=self.senior.pk).update(
            archived_at=timezone.now() - timedelta(days=365 * 10 + 5)
        )
        self.client.post(del_url)
        self.assertFalse(SeniorCitizen.objects.filter(pk=self.senior.pk).exists())
        self.assertTrue(AuditLog.objects.filter(action='senior.permanent_delete').exists())

    def test_senior_registration_validation_and_double_submit(self):
        self.client.force_login(self.bhw1)
        base = {
            'first_name': 'QA_TEST_Juan', 'last_name': 'Dela Cruz', 'birth_date': '1955-01-10',
            'sex': 'M', 'barangay': 'Poblacion', 'contact_number': '09171234567', 'consent': 'on',
        }
        # Age > 120 rejected
        self.client.post(reverse('senior_register'), {**base, 'birth_date': '1890-01-01'})
        self.assertFalse(SeniorCitizen.objects.filter(first_name='QA_TEST_Juan').exists())

        # Bad phone rejected
        self.client.post(reverse('senior_register'), {**base, 'contact_number': 'not-a-phone'})
        self.assertFalse(SeniorCitizen.objects.filter(first_name='QA_TEST_Juan').exists())

        # Double submit creates only 1 record
        self.client.post(reverse('senior_register'), base)
        self.client.post(reverse('senior_register'), base)
        self.assertEqual(SeniorCitizen.objects.filter(first_name='QA_TEST_Juan').count(), 1)

    # ── Settings Persistence & Sign Out Everywhere ────────────────────────
    def test_settings_preferences_and_sign_out_everywhere(self):
        self.client.force_login(self.bhw1)
        self.client.post(reverse('settings'), {'critical_alerts': 'on', 'high_contrast': 'on'})
        resp = self.client.get(reverse('settings'))
        self.assertTrue(resp.context['prefs']['high_contrast'])
        self.assertFalse(resp.context['prefs']['daily_summaries'])

        self.assertEqual(self.client.post(reverse('sign_out_everywhere')).status_code, 302)
        self.assertEqual(self.client.get(reverse('home')).status_code, 302)
