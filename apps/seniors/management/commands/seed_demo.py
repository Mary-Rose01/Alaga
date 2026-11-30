import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.seniors.models import (
    ChronicCondition, SeniorAssignment, SeniorCitizen, SeniorCondition,
)
from apps.visits.models import HealthVisit

DEMO_PASSWORD = 'AlagaDemo#2026'

SENIORS = [
    ('Lourdes', 'Reyes', 'F', 1948, 'San Roque'), ('Ernesto', 'Santos', 'M', 1950, 'San Roque'),
    ('Carmelita', 'Dela Cruz', 'F', 1945, 'Poblacion'), ('Rodolfo', 'Garcia', 'M', 1952, 'Poblacion'),
    ('Teresita', 'Mendoza', 'F', 1955, 'Santa Cruz'), ('Fernando', 'Bautista', 'M', 1941, 'Santa Cruz'),
    ('Remedios', 'Aquino', 'F', 1949, 'San Isidro'), ('Alfredo', 'Villanueva', 'M', 1947, 'San Isidro'),
    ('Natividad', 'Ramos', 'F', 1953, 'San Roque'), ('Basilio', 'Cruz', 'M', 1944, 'Poblacion'),
    ('Concepcion', 'Navarro', 'F', 1957, 'Santa Cruz'), ('Eduardo', 'Castillo', 'M', 1951, 'San Isidro'),
    ('Felicidad', 'Domingo', 'F', 1946, 'San Roque'), ('Gregorio', 'Pascual', 'M', 1954, 'Poblacion'),
    ('Milagros', 'Soriano', 'F', 1943, 'Santa Cruz'),
]
CONDITIONS = ['Hypertension', 'Diabetes Mellitus', 'Arthritis', 'COPD', 'Heart Disease']


class Command(BaseCommand):
    help = 'Populate the database with demo users, seniors, assignments and visits.'

    @transaction.atomic
    def handle(self, *args, **opts):
        if SeniorCitizen.objects.exists() or HealthVisit.objects.exists():
            self.stdout.write('Seniors/visits already exist; nothing seeded.')
            return
        random.seed(42)
        now = timezone.now()

        def user(username, first, last, role, **extra):
            u, created = CustomUser.objects.get_or_create(
                username=username,
                defaults=dict(first_name=first, last_name=last, role=role,
                              email=f'{username}@alaga.test', **extra))
            if created:
                u.set_password(DEMO_PASSWORD)
                u.save()
            return u

        mho = user('mho_admin', 'Maria', 'Lopez', 'MHO', is_staff=True)
        bhws = [user('bhw_ana', 'Ana', 'Torres', 'BHW'),
                user('bhw_jose', 'Jose', 'Rivera', 'BHW'),
                user('bhw_liza', 'Liza', 'Fernandez', 'BHW')]

        conds = [ChronicCondition.objects.get_or_create(name=n)[0] for n in CONDITIONS]

        # Sample barangay anchor points around Cebu City (leave the last 2 seniors unpinned
        # so the map's "missing location" counter and modal can be exercised immediately).
        brgy_centers = {
            'San Roque': (10.2950, 123.9055),
            'Poblacion': (10.3157, 123.8854),
            'Santa Cruz': (10.3088, 123.8932),
            'San Isidro': (10.3245, 123.8980),
        }

        seniors = []
        for i, (fn, ln, sex, year, brgy) in enumerate(SENIORS):
            if i < len(SENIORS) - 2:
                base_lat, base_lng = brgy_centers[brgy]
                lat = Decimal(f'{base_lat + random.uniform(-0.006, 0.006):.6f}')
                lng = Decimal(f'{base_lng + random.uniform(-0.006, 0.006):.6f}')
            else:
                lat, lng = None, None
            s = SeniorCitizen.objects.create(
                registered_by=bhws[i % 3], first_name=fn, last_name=ln, sex=sex,
                birth_date=f'{year}-0{(i % 9) + 1}-1{i % 9}', civil_status='Married',
                contact_number=f'0917{1000000 + i * 1111:07d}', osca_id=f'OSCA-2026-{i + 1:04d}',
                barangay=brgy, city_municipality='Cebu City', province='Cebu',
                latitude=lat, longitude=lng, status='Active')
            seniors.append(s)
            for c in random.sample(conds, random.randint(1, 2)):
                SeniorCondition.objects.create(senior=s, condition=c)
            SeniorAssignment.objects.create(senior=s, worker=bhws[i % 3], assigned_by=mho, is_primary=True)

        # Visit history: seniors 0-9 visited recently, 10-12 visited long ago, 13-14 never.
        count = 0
        for i, s in enumerate(seniors):
            if i >= 13:
                continue
            ages = ([random.randint(1, 25), random.randint(30, 120)] if i < 10
                    else [random.randint(45, 150)])
            for d in ages:
                high = random.random() < 0.3
                alert = random.choice(['Critical', 'Warning']) if high else ''
                v = HealthVisit.objects.create(
                    senior=s, worker=bhws[i % 3], visited_at=now - timedelta(days=d),
                    visit_type=random.choice(['Routine', 'Follow-up']), visit_location='Home',
                    systolic_bp=random.randint(150, 180) if high else random.randint(110, 135),
                    diastolic_bp=random.randint(95, 110) if high else random.randint(70, 85),
                    pulse_rate=random.randint(62, 98), temperature_c=36.5,
                    oxygen_saturation=random.randint(94, 99), mobility='Assisted',
                    alert_level=alert,
                    alert_reasons='Elevated blood pressure reading' if high else '',
                    follow_up_date=(now + timedelta(days=random.randint(-10, 14))).date() if high else None,
                    notes='Seeded demo visit.')
                count += 1
        self.stdout.write(self.style.SUCCESS(
            f'Seeded {len(seniors)} seniors, {count} visits, 4 users '
            f'(password for all demo users: {DEMO_PASSWORD}).'))
