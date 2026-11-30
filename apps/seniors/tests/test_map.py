from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import AuditLog
from apps.seniors.forms import SeniorEditForm, SeniorRegistrationForm
from apps.seniors.models import (
    ChronicCondition,
    EmergencyContact,
    SeniorAllergy,
    SeniorAssignment,
    SeniorCitizen,
    SeniorCondition,
    SeniorMedication,
)
from apps.visits.models import HealthVisit

User = get_user_model()


class SeniorMapTests(TestCase):
    def setUp(self):
        self.map_url = reverse('senior_map')
        self.data_url = reverse('senior_map_data')

        self.mho = User.objects.create_user(
            username='mho_map', password='pw', role='MHO',
            first_name='Maria', last_name='Lopez', is_approved=True,
        )
        self.bhw1 = User.objects.create_user(
            username='bhw_map_1', password='pw', role='BHW',
            first_name='Ana', last_name='Torres', is_approved=True,
        )
        self.bhw2 = User.objects.create_user(
            username='bhw_map_2', password='pw', role='BHW',
            first_name='Jose', last_name='Rivera', is_approved=True,
        )

        self.cond_htn = ChronicCondition.objects.create(name='Hypertension')
        self.cond_dm = ChronicCondition.objects.create(name='Diabetes')

        # Active senior assigned to bhw1 WITH coordinates + visits
        self.s_bhw1 = SeniorCitizen.objects.create(
            first_name='Lourdes',
            last_name='Reyes',
            birth_date=date(1948, 4, 12),
            sex='F',
            contact_number='09171234567',
            osca_id='OSCA-MAP-001',
            philhealth_number='PH-MAP-001',
            street_address='123 Mango St',
            barangay='San Roque',
            city_municipality='Cebu City',
            province='Cebu',
            latitude=Decimal('10.315700'),
            longitude=Decimal('123.885400'),
            status='Active',
            registered_by=self.bhw1,
        )
        SeniorAssignment.objects.create(
            senior=self.s_bhw1, worker=self.bhw1, assigned_by=self.mho, is_primary=True,
        )
        SeniorCondition.objects.create(senior=self.s_bhw1, condition=self.cond_htn)
        SeniorMedication.objects.create(senior=self.s_bhw1, name='Amlodipine', dosage='5mg')
        SeniorAllergy.objects.create(senior=self.s_bhw1, allergen='Penicillin')
        EmergencyContact.objects.create(
            senior=self.s_bhw1, full_name='Pedro Reyes', phone_number='09179999999',
        )

        # Active senior assigned to bhw1 WITHOUT coordinates
        self.s_no_loc = SeniorCitizen.objects.create(
            first_name='Ernesto',
            last_name='Santos',
            birth_date=date(1950, 6, 20),
            sex='M',
            barangay='San Roque',
            city_municipality='Cebu City',
            province='Cebu',
            latitude=None,
            longitude=None,
            status='Active',
            registered_by=self.bhw1,
        )
        SeniorAssignment.objects.create(
            senior=self.s_no_loc, worker=self.bhw1, assigned_by=self.mho, is_primary=True,
        )

        # Active senior assigned to bhw2 WITH coordinates
        self.s_bhw2 = SeniorCitizen.objects.create(
            first_name='Carmelita',
            last_name='Dela Cruz',
            birth_date=date(1945, 9, 1),
            sex='F',
            barangay='Poblacion',
            city_municipality='Cebu City',
            province='Cebu',
            latitude=Decimal('10.320100'),
            longitude=Decimal('123.890200'),
            status='Active',
            registered_by=self.bhw2,
        )
        SeniorAssignment.objects.create(
            senior=self.s_bhw2, worker=self.bhw2, assigned_by=self.mho, is_primary=True,
        )
        SeniorCondition.objects.create(senior=self.s_bhw2, condition=self.cond_dm)

        # Past (unassigned) senior for bhw1 — must NOT be visible to bhw1
        self.s_unassigned = SeniorCitizen.objects.create(
            first_name='Rodolfo',
            last_name='Garcia',
            birth_date=date(1952, 2, 14),
            sex='M',
            barangay='Poblacion',
            latitude=Decimal('10.310000'),
            longitude=Decimal('123.880000'),
            status='Active',
        )
        SeniorAssignment.objects.create(
            senior=self.s_unassigned,
            worker=self.bhw1,
            assigned_by=self.mho,
            unassigned_at=timezone.now() - timedelta(days=2),
        )

        # Archived, deceased, and transferred seniors (all with coordinates)
        self.s_archived = SeniorCitizen.objects.create(
            first_name='Archived',
            last_name='Senior',
            birth_date=date(1944, 1, 1),
            sex='M',
            barangay='San Roque',
            latitude=Decimal('10.311100'),
            longitude=Decimal('123.881100'),
            status='Archived',
            archived_at=timezone.now() - timedelta(days=10),
        )
        self.s_deceased = SeniorCitizen.objects.create(
            first_name='Deceased',
            last_name='Senior',
            birth_date=date(1940, 3, 3),
            sex='F',
            barangay='San Roque',
            latitude=Decimal('10.312200'),
            longitude=Decimal('123.882200'),
            status='Deceased',
            date_of_death=date(2025, 1, 15),
        )
        self.s_transferred = SeniorCitizen.objects.create(
            first_name='Transferred',
            last_name='Senior',
            birth_date=date(1946, 7, 7),
            sex='F',
            barangay='San Roque',
            latitude=Decimal('10.313300'),
            longitude=Decimal('123.883300'),
            status='Transferred',
            transferred_to='Mandaue City',
        )

        now = timezone.now()
        # Older visit for s_bhw1 = Normal (''), newer visit = Critical
        HealthVisit.objects.create(
            senior=self.s_bhw1, worker=self.bhw1,
            visited_at=now - timedelta(days=30), alert_level='',
        )
        HealthVisit.objects.create(
            senior=self.s_bhw1, worker=self.bhw1,
            visited_at=now - timedelta(days=2), alert_level='Critical',
        )
        # Even newer archived visit should be ignored
        HealthVisit.objects.create(
            senior=self.s_bhw1, worker=self.bhw1,
            visited_at=now - timedelta(days=1), alert_level='Warning',
            archived_at=now,
        )
        # Normal latest visit for s_bhw2
        HealthVisit.objects.create(
            senior=self.s_bhw2, worker=self.bhw2,
            visited_at=now - timedelta(days=5), alert_level='',
        )

    def test_unauthenticated_redirected_to_login(self):
        resp_page = self.client.get(self.map_url)
        self.assertEqual(resp_page.status_code, 302)
        self.assertIn(reverse('login'), resp_page.url)

        resp_data = self.client.get(self.data_url)
        self.assertEqual(resp_data.status_code, 302)
        self.assertIn(reverse('login'), resp_data.url)

    def test_non_get_returns_405(self):
        self.client.force_login(self.mho)
        self.assertEqual(self.client.post(self.data_url).status_code, 405)
        self.assertEqual(self.client.post(self.map_url).status_code, 405)

    def test_bhw_sees_only_active_assigned_seniors(self):
        self.client.force_login(self.bhw1)
        resp = self.client.get(self.data_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Cache-Control'], 'no-store')

        body = resp.json()
        ids = {s['id'] for s in body['seniors']}
        self.assertEqual(ids, {self.s_bhw1.pk})
        self.assertEqual(body['count'], 1)
        self.assertEqual(body['missing_location_count'], 1)
        self.assertNotIn(self.s_bhw2.pk, ids)
        self.assertNotIn(self.s_unassigned.pk, ids)

        # Tampering with assigned_worker or include_inactive must NOT leak other seniors
        resp_tamper = self.client.get(
            self.data_url,
            {'assigned_worker': self.bhw2.pk, 'include_inactive': '1', 'status': 'all'},
        )
        self.assertEqual(resp_tamper.status_code, 200)
        tamper_ids = {s['id'] for s in resp_tamper.json()['seniors']}
        self.assertEqual(tamper_ids, {self.s_bhw1.pk})

    def test_mho_sees_all_active_in_scope_and_can_include_inactive(self):
        self.client.force_login(self.mho)
        resp = self.client.get(self.data_url)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()

        ids = {s['id'] for s in body['seniors']}
        self.assertEqual(ids, {self.s_bhw1.pk, self.s_bhw2.pk, self.s_unassigned.pk})
        self.assertEqual(body['count'], 3)
        self.assertEqual(body['missing_location_count'], 1)

        # Archived, deceased, transferred excluded by default
        self.assertNotIn(self.s_archived.pk, ids)
        self.assertNotIn(self.s_deceased.pk, ids)
        self.assertNotIn(self.s_transferred.pk, ids)

        # MHO can opt into include_inactive=1
        resp_all = self.client.get(self.data_url, {'include_inactive': '1'})
        all_ids = {s['id'] for s in resp_all.json()['seniors']}
        self.assertTrue({self.s_archived.pk, self.s_deceased.pk, self.s_transferred.pk}.issubset(all_ids))

        # MHO can filter by assigned_worker
        resp_w2 = self.client.get(self.data_url, {'assigned_worker': self.bhw2.pk})
        self.assertEqual({s['id'] for s in resp_w2.json()['seniors']}, {self.s_bhw2.pk})

    def test_alert_level_reflects_most_recent_active_visit(self):
        self.client.force_login(self.mho)
        body = self.client.get(self.data_url).json()
        by_id = {s['id']: s for s in body['seniors']}

        self.assertEqual(by_id[self.s_bhw1.pk]['alert_level'], 'critical')
        self.assertIsNotNone(by_id[self.s_bhw1.pk]['last_visit'])
        self.assertEqual(by_id[self.s_bhw2.pk]['alert_level'], 'normal')
        self.assertEqual(by_id[self.s_unassigned.pk]['alert_level'], 'none')
        self.assertIsNone(by_id[self.s_unassigned.pk]['last_visit'])

        # Multi-select alert_level filtering
        resp_filtered = self.client.get(self.data_url, {'alert_level': ['critical', 'none']})
        filtered_ids = {s['id'] for s in resp_filtered.json()['seniors']}
        self.assertEqual(filtered_ids, {self.s_bhw1.pk, self.s_unassigned.pk})

    def test_invalid_filter_values_do_not_500(self):
        self.client.force_login(self.mho)
        resp = self.client.get(
            self.data_url,
            {
                'alert_level': 'nonexistent_level',
                'condition': 'not-an-int',
                'assigned_worker': '-99',
                'status': 'bogus_status',
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['count'], 3)

    def test_json_contains_no_sensitive_fields(self):
        self.client.force_login(self.bhw1)
        resp = self.client.get(self.data_url)
        raw_text = resp.content.decode('utf-8')
        body = resp.json()

        allowed_keys = {'id', 'name', 'lat', 'lng', 'alert_level', 'barangay', 'last_visit', 'url'}
        for item in body['seniors']:
            self.assertEqual(set(item.keys()), allowed_keys)

        for secret in (
            '09171234567',
            'OSCA-MAP-001',
            'PH-MAP-001',
            '123 Mango St',
            'Amlodipine',
            'Penicillin',
            'Pedro Reyes',
            '09179999999',
            'Hypertension',
        ):
            self.assertNotIn(secret, raw_text)

    def test_audit_log_records_viewed_map_without_individual_seniors(self):
        self.client.force_login(self.bhw1)
        before_count = AuditLog.objects.filter(action='viewed_map').count()
        self.client.get(self.data_url, {'barangay': 'San Roque'})

        logs = AuditLog.objects.filter(action='viewed_map')
        self.assertEqual(logs.count(), before_count + 1)
        entry = logs.first()
        self.assertEqual(entry.actor, self.bhw1)
        self.assertEqual(entry.changes.get('returned_count'), 1)
        self.assertEqual(entry.changes.get('filters'), {'barangay': 'San Roque'})
        self.assertNotIn('Lourdes', str(entry.changes))

    def test_map_page_renders_for_both_roles(self):
        self.client.force_login(self.bhw1)
        resp_bhw = self.client.get(self.map_url)
        self.assertEqual(resp_bhw.status_code, 200)
        self.assertNotContains(resp_bhw, 'filterIncludeInactive')

        self.client.force_login(self.mho)
        resp_mho = self.client.get(self.map_url)
        self.assertEqual(resp_mho.status_code, 200)
        self.assertContains(resp_mho, 'filterIncludeInactive')

    def test_coordinate_validation_on_senior_forms(self):
        base_data = {
            'first_name': 'Lourdes',
            'last_name': 'Reyes',
            'birth_date': '1948-04-12',
            'sex': 'F',
            'barangay': 'San Roque',
        }
        # Out of range latitude
        form_bad_lat = SeniorEditForm(data={**base_data, 'latitude': '95.0', 'longitude': '123.8'}, instance=self.s_bhw1)
        self.assertFalse(form_bad_lat.is_valid())
        self.assertIn('latitude', form_bad_lat.errors)

        # Out of range longitude
        form_bad_lng = SeniorEditForm(data={**base_data, 'latitude': '10.3', 'longitude': '190.0'}, instance=self.s_bhw1)
        self.assertFalse(form_bad_lng.is_valid())
        self.assertIn('longitude', form_bad_lng.errors)

        # Only one coordinate supplied
        form_half = SeniorEditForm(data={**base_data, 'latitude': '10.3', 'longitude': ''}, instance=self.s_bhw1)
        self.assertFalse(form_half.is_valid())

        # Both blank is valid (optional)
        form_blank = SeniorRegistrationForm(data={**base_data, 'consent': True})
        self.assertTrue(form_blank.is_valid())
