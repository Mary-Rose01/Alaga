from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.visits.models import HealthVisit

from .models import (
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

        # Unknown role -> 404
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)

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
