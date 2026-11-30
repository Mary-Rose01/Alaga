from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.visits.models import HealthVisit

from apps.seniors.models import (
    ChronicCondition, EmergencyContact, SeniorAllergy, SeniorAssignment,
    SeniorCitizen, SeniorCondition, SeniorMedication,
)

User = get_user_model()


class SeniorDetailTests(TestCase):
    def setUp(self):
        self.mho = User.objects.create_user(
            username='mho1', password='pw', role='MHO', first_name='Maria', last_name='Lopez'
        )
        self.bhw1 = User.objects.create_user(
            username='bhw1', password='pw', role='BHW', first_name='Ana', last_name='Torres'
        )
        self.bhw2 = User.objects.create_user(
            username='bhw2', password='pw', role='BHW', first_name='Jose', last_name='Rivera'
        )
        self.other = User.objects.create_user(
            username='guest1', password='pw', role='GUEST'
        )

        self.senior = SeniorCitizen.objects.create(
            first_name='Lourdes',
            last_name='Reyes',
            birth_date=date(1950, 5, 10),
            sex='F',
            civil_status='Widowed',
            barangay='San Roque',
            city_municipality='Danao City',
            province='Cebu',
            latitude=Decimal('10.520500'),
            longitude=Decimal('124.027300'),
            status='Active',
            registered_by=self.bhw1,
        )
        SeniorAssignment.objects.create(
            senior=self.senior, worker=self.bhw1, assigned_by=self.mho, is_primary=True
        )
        cond = ChronicCondition.objects.create(name='Hypertension')
        SeniorCondition.objects.create(
            senior=self.senior, condition=cond, diagnosed_on=date(2020, 3, 1)
        )
        SeniorMedication.objects.create(
            senior=self.senior, name='Amlodipine', dosage='5mg', frequency='Once daily'
        )
        SeniorAllergy.objects.create(
            senior=self.senior, allergen='Penicillin', reaction='Rash'
        )
        EmergencyContact.objects.create(
            senior=self.senior,
            full_name='Pedro Reyes',
            relationship='Son',
            phone_number='09171234567',
            is_primary=True,
        )

        now = timezone.now()
        self.visit = HealthVisit.objects.create(
            senior=self.senior,
            worker=self.bhw1,
            visited_at=now - timedelta(days=5),
            visit_type='Follow-up',
            visit_location='Home',
            systolic_bp=165,
            diastolic_bp=102,
            weight_kg=Decimal('60.00'),
            height_cm=Decimal('155.00'),
            blood_glucose_mgdl=150,
            glucose_type=1,
            pain_score=5,
            alert_level='Critical',
            alert_reasons='Stage 2 hypertension reading',
            follow_up_date=date.today() - timedelta(days=2),
            symptoms='Headache',
        )

    def test_derived_properties(self):
        today = date.today()
        expected_age = today.year - 1950 - ((today.month, today.day) < (5, 10))
        self.assertEqual(self.senior.age, expected_age)
        self.assertEqual(self.visit.bmi, 25.0)

    def test_access_rules_return_404_not_403(self):
        url = reverse('senior_detail', args=[self.senior.pk])

        # Assigned BHW -> 200, no Reassign button
        self.client.force_login(self.bhw1)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'Reassign</a>')

        # Unassigned BHW -> 404
        self.client.force_login(self.bhw2)
        self.assertEqual(self.client.get(url).status_code, 404)

        # Unknown role -> 403 (default deny)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 403)

        # MHO -> 200, sees Reassign link
        self.client.force_login(self.mho)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Reassign</a>')

    def test_profile_content_and_supporting_records(self):
        self.client.force_login(self.mho)
        resp = self.client.get(reverse('senior_detail', args=[self.senior.pk]))
        self.assertEqual(resp.status_code, 200)
        for text in (
            'Lourdes Reyes',
            '165/102',
            '25.0',
            'Stage 2 hypertension reading',
            'Overdue Follow-up',
            'Hypertension',
            'Amlodipine',
            'Penicillin',
            'Pedro Reyes',
            'vitals-chart-data',
            'seniorLocationMap',
        ):
            self.assertContains(resp, text)

    def test_archived_or_deceased_is_read_only(self):
        self.senior.date_of_death = date(2026, 1, 15)
        self.senior.status = 'Deceased'
        self.senior.save()

        self.client.force_login(self.mho)
        resp = self.client.get(reverse('senior_detail', args=[self.senior.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Record is read-only.')
        self.assertContains(resp, 'disabled title="Read-only record"')


class WorkloadAndPaginationTests(TestCase):
    def setUp(self):
        self.mho = User.objects.create_user(
            username='mho_pag', password='pw', role='MHO', first_name='Maria', last_name='Lopez'
        )
        self.bhw_a = User.objects.create_user(
            username='bhw_alpha', password='pw', role='BHW', first_name='Alpha', last_name='Worker'
        )
        self.bhw_b = User.objects.create_user(
            username='bhw_beta', password='pw', role='BHW', first_name='Beta', last_name='Nurse'
        )
        self.seniors = []
        for i in range(1, 19):  # 18 seniors -> >10 for assignments and >15 for 15-row tables
            s = SeniorCitizen.objects.create(
                first_name=f'Senior{i:02d}',
                last_name=f'Test{i:02d}',
                birth_date=date(1950, 1, 1),
                sex='F' if i % 2 else 'M',
                barangay='San Roque',
                city_municipality='Danao City',
                osca_id=f'OSCA-{i:04d}',
                status='Active',
                registered_by=self.mho,
            )
            self.seniors.append(s)
            worker = self.bhw_a if i <= 12 else self.bhw_b
            SeniorAssignment.objects.create(
                senior=s, worker=worker, assigned_by=self.mho, is_primary=True
            )
            HealthVisit.objects.create(
                senior=s,
                worker=worker,
                visited_at=timezone.now() - timedelta(days=40 + i),
                visit_type='Routine',
                visit_location='Home',
                alert_level='Warning',
                alert_reasons=f'Checkup {i}',
                follow_up_date=date.today() - timedelta(days=1),
            )

    def test_bhw_workload_pagination_10_rows_and_dropdown_complete(self):
        self.client.force_login(self.mho)
        resp = self.client.get(reverse('bhw_workload'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context['assignments']), 10)
        self.assertEqual(resp.context['page_obj'].paginator.count, 18)
        self.assertEqual(resp.context['page_obj'].paginator.num_pages, 2)
        # All 18 eligible seniors are available in the searchable dropdown
        self.assertEqual(len(resp.context['dropdown_seniors']), 18)
        self.assertContains(resp, 'Page 1 of 2')

        # Page 2 has remaining 8
        resp2 = self.client.get(reverse('bhw_workload') + '?page=2')
        self.assertEqual(len(resp2.context['assignments']), 8)
        self.assertContains(resp2, 'Page 2 of 2')

    def test_bhw_workload_search_by_senior_and_bhw(self):
        self.client.force_login(self.mho)
        # Search by senior OSCA ID
        resp_s = self.client.get(reverse('bhw_workload') + '?q=OSCA-0005')
        self.assertEqual(resp_s.context['page_obj'].paginator.count, 1)
        self.assertContains(resp_s, 'Test05, Senior05')

        # Search by BHW username -> returns all 12 assigned to bhw_alpha (paginated 10 + 2)
        resp_b = self.client.get(reverse('bhw_workload') + '?q=bhw_alpha')
        self.assertEqual(resp_b.context['page_obj'].paginator.count, 12)
        self.assertEqual(len(resp_b.context['assignments']), 10)
        self.assertIn('q=bhw_alpha', resp_b.context['pagination_query'])

        resp_b2 = self.client.get(reverse('bhw_workload') + '?q=bhw_alpha&page=2')
        self.assertEqual(len(resp_b2.context['assignments']), 2)

    def test_bhw_workload_preserves_page_after_assignment_post(self):
        self.client.force_login(self.mho)
        resp = self.client.post(reverse('bhw_workload'), {
            'senior_id': self.seniors[0].pk,
            'worker_id': self.bhw_b.pk,
            'page': '2',
            'q': 'Test',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertIn('page=2', resp['Location'])
        self.assertIn('q=Test', resp['Location'])

    def test_other_data_heavy_pages_paginate_at_15_rows(self):
        self.client.force_login(self.mho)
        for url_name, ctx_key in (
            ('visit_log', 'visits'),
            ('overdue_visits', 'seniors'),
            ('reports', 'recent_visits'),
            ('health_alerts', 'alerts'),
            ('senior_list', 'seniors'),
        ):
            r1 = self.client.get(reverse(url_name))
            self.assertEqual(r1.status_code, 200, url_name)
            self.assertEqual(len(r1.context[ctx_key]), 15, url_name)
            self.assertEqual(r1.context['page_obj'].paginator.count, 18, url_name)
            self.assertEqual(r1.context['page_obj'].paginator.num_pages, 2, url_name)

            r2 = self.client.get(reverse(url_name) + '?page=2')
            self.assertEqual(len(r2.context[ctx_key]), 3, url_name)
