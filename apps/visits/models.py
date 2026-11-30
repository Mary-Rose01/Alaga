from datetime import timedelta
from decimal import Decimal

# pyrefly: ignore [missing-import]
from django.conf import settings
# pyrefly: ignore [missing-import]
from django.core.validators import MaxValueValidator, MinValueValidator
# pyrefly: ignore [missing-import]
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
# pyrefly: ignore [missing-import]
from apps.seniors.models import SeniorCitizen

RETENTION_YEARS = 10


class HealthVisitQuerySet(models.QuerySet):
    def active(self):
        return self.filter(archived_at__isnull=True)


class HealthVisit(models.Model):
    """
    HEALTH VISIT entity in ERD.
    Records each health visit conducted by a worker for a senior citizen.
    PK: id (bigint), FK: senior_id, FK: worker_id.
    """
    VISIT_TYPE_CHOICES = [
        ('Routine', 'Routine'),
        ('Follow-up', 'Follow-up'),
        ('Emergency', 'Emergency'),
    ]
    VISIT_LOCATION_CHOICES = [
        ('Home', 'Home'),
        ('Clinic', 'Clinic'),
        ('Hospital', 'Hospital'),
    ]
    MOBILITY_CHOICES = [
        ('Normal', 'Normal'),
        ('Assisted', 'Assisted'),
        ('Bedbound', 'Bedbound'),
    ]

    # FK: senior_id bigint → SeniorCitizen
    senior = models.ForeignKey(
        SeniorCitizen,
        on_delete=models.CASCADE,
        related_name='health_visits',
        db_column='senior_id',
    )
    # FK: worker_id bigint → CustomUser (the BHW who conducted the visit)
    worker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='conducted_visits',
        db_column='worker_id',
    )
    # timestamp — when the visit occurred
    visited_at = models.DateTimeField()
    # varchar(10)
    visit_type = models.CharField(max_length=10, choices=VISIT_TYPE_CHOICES, blank=True)
    # varchar(10)
    visit_location = models.CharField(max_length=10, choices=VISIT_LOCATION_CHOICES, blank=True)

    # ── Vital Signs ─────────────────────────────────────────────────────────
    systolic_bp = models.IntegerField(
        null=True, blank=True, validators=[MinValueValidator(50), MaxValueValidator(300)]
    )
    diastolic_bp = models.IntegerField(
        null=True, blank=True, validators=[MinValueValidator(30), MaxValueValidator(200)]
    )
    weight_kg = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal('10.00')), MaxValueValidator(Decimal('300.00'))],
    )
    height_cm = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal('50.00')), MaxValueValidator(Decimal('250.00'))],
    )
    pulse_rate = models.IntegerField(
        null=True, blank=True, validators=[MinValueValidator(20), MaxValueValidator(250)]
    )
    respiratory_rate = models.IntegerField(
        null=True, blank=True, validators=[MinValueValidator(5), MaxValueValidator(60)]
    )
    temperature_c = models.DecimalField(
        max_digits=4, decimal_places=1, null=True, blank=True,
        validators=[MinValueValidator(Decimal('30.0')), MaxValueValidator(Decimal('45.0'))],
    )
    oxygen_saturation = models.IntegerField(
        null=True, blank=True, validators=[MinValueValidator(50), MaxValueValidator(100)]
    )
    blood_glucose_mgdl = models.IntegerField(
        null=True, blank=True, validators=[MinValueValidator(20), MaxValueValidator(800)]
    )
    glucose_type = models.IntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(2)]
    )

    # ── Assessment ──────────────────────────────────────────────────────────
    pain_score = models.IntegerField(
        null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(10)]
    )
    mobility = models.CharField(max_length=10, choices=MOBILITY_CHOICES, blank=True)
    fell_recently = models.IntegerField(
        null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(1)]
    )
    symptoms = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    # ── Follow-up / Referral ─────────────────────────────────────────────────
    referred_to = models.CharField(max_length=50, blank=True)
    follow_up_date = models.DateField(null=True, blank=True)
    alert_level = models.CharField(max_length=50, blank=True)
    alert_reasons = models.TextField(blank=True)

    # ── Soft-archive / Retention ─────────────────────────────────────────────
    archived_at = models.DateTimeField(null=True, blank=True)

    # ── Timestamps ───────────────────────────────────────────────────────────
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = HealthVisitQuerySet.as_manager()

    class Meta:
        db_table = 'visits_healthvisit'
        verbose_name = 'Health Visit'
        verbose_name_plural = 'Health Visits'
        ordering = ['-visited_at']
        constraints = [
            models.CheckConstraint(
                condition=Q(systolic_bp__isnull=True) | Q(systolic_bp__gte=50, systolic_bp__lte=300),
                name='visit_systolic_bp_range',
            ),
            models.CheckConstraint(
                condition=Q(diastolic_bp__isnull=True) | Q(diastolic_bp__gte=30, diastolic_bp__lte=200),
                name='visit_diastolic_bp_range',
            ),
            models.CheckConstraint(
                condition=(
                    Q(systolic_bp__isnull=True)
                    | Q(diastolic_bp__isnull=True)
                    | Q(systolic_bp__gt=F('diastolic_bp'))
                ),
                name='visit_systolic_gt_diastolic',
            ),
            models.CheckConstraint(
                condition=Q(oxygen_saturation__isnull=True) | Q(oxygen_saturation__gte=50, oxygen_saturation__lte=100),
                name='visit_spo2_range',
            ),
            models.CheckConstraint(
                condition=Q(pain_score__isnull=True) | Q(pain_score__gte=0, pain_score__lte=10),
                name='visit_pain_score_range',
            ),
            models.CheckConstraint(
                condition=Q(pulse_rate__isnull=True) | Q(pulse_rate__gte=20, pulse_rate__lte=250),
                name='visit_pulse_rate_range',
            ),
        ]

    @property
    def is_archived(self):
        return self.archived_at is not None

    @property
    def eligible_for_permanent_delete(self):
        """Health records may only be permanently deleted >= 10 years after archival."""
        if not self.archived_at:
            return False
        cutoff = timezone.now() - timedelta(days=365 * RETENTION_YEARS)
        return self.archived_at <= cutoff

    @property
    def bmi(self):
        """Derived Body Mass Index (kg/m^2) from weight_kg and height_cm."""
        if not self.weight_kg or not self.height_cm or self.height_cm <= 0:
            return None
        height_m = float(self.height_cm) / 100.0
        return round(float(self.weight_kg) / (height_m * height_m), 1)

    @property
    def glucose_type_label(self):
        return {1: 'Fasting', 2: 'Random'}.get(self.glucose_type, '')

    def __str__(self):
        return f"Visit [{self.pk}] – {self.senior} on {self.visited_at:%Y-%m-%d}"
