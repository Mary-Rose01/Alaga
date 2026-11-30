from datetime import date, timedelta
# pyrefly: ignore [missing-import]
from django.conf import settings
# pyrefly: ignore [missing-import]
from django.db import models
from django.utils import timezone

RETENTION_YEARS = 10


class SeniorCitizenQuerySet(models.QuerySet):
    """Reusable access-control queryset for SeniorCitizen records."""

    def visible_to(self, user):
        """
        Scope seniors to what the user is permitted to view:
        - MHO: seniors in the user's LGU (or all seniors when no LGU is set on the user).
        - BHW: seniors with an active assignment to that worker.
        - Anyone else: empty queryset (callers using get_object_or_404 return 404).
        """
        if not user or not getattr(user, 'is_authenticated', False):
            return self.none()
        # Accounts still awaiting MHO approval never see senior data.
        if not getattr(user, 'is_approved', True):
            return self.none()

        role = getattr(user, 'role', '')
        if role == 'MHO':
            user_lgu = (
                getattr(user, 'lgu', None)
                or getattr(user, 'city_municipality', None)
                or ''
            ).strip()
            if user_lgu:
                return self.filter(city_municipality__iexact=user_lgu)
            return self

        if role == 'BHW':
            return self.filter(
                assignments__worker=user,
                assignments__unassigned_at__isnull=True,
            ).distinct()

        return self.none()

    def active(self):
        """Seniors who are not archived or deceased."""
        return self.filter(archived_at__isnull=True, date_of_death__isnull=True)

    def exclude_inactive(self):
        """Exclude archived, deceased, or transferred seniors."""
        return (
            self.filter(archived_at__isnull=True, date_of_death__isnull=True)
            .exclude(status__iexact='archived')
            .exclude(status__iexact='deceased')
            .exclude(status__iexact='transferred')
            .filter(transferred_to='')
        )


class ChronicCondition(models.Model):
    """
    CHRONIC CONDITION entity in ERD.
    Reference/lookup table for chronic medical conditions.
    PK: id (bigint), UK: name (varchar100).
    """
    # PK: id bigint — Django BigAutoField added via DEFAULT_AUTO_FIELD
    # UK: name varchar(100)
    name = models.CharField(max_length=100, unique=True)
    # description text
    description = models.TextField(blank=True)

    class Meta:
        db_table = 'seniors_chroniccondition'
        verbose_name = 'Chronic Condition'
        verbose_name_plural = 'Chronic Conditions'
        ordering = ['name']

    def __str__(self):
        return self.name


class SeniorCitizen(models.Model):
    """
    SENIOR CITIZEN entity in ERD.
    Core entity representing a registered senior citizen.
    PK: id (bigint), FK: registered_by_id → CustomUser.
    UK: osca_id, philhealth_number.
    """
    SEX_CHOICES = [
        ('M', 'Male'),
        ('F', 'Female'),
    ]
    CIVIL_STATUS_CHOICES = [
        ('Single', 'Single'),
        ('Married', 'Married'),
        ('Widowed', 'Widowed'),
        ('Divorced', 'Divorced'),
        ('Separated', 'Separated'),
    ]
    BLOOD_TYPE_CHOICES = [
        ('A+', 'A+'), ('A-', 'A-'),
        ('B+', 'B+'), ('B-', 'B-'),
        ('AB+', 'AB+'), ('AB-', 'AB-'),
        ('O+', 'O+'), ('O-', 'O-'),
    ]
    LIVING_ARRANGEMENT_CHOICES = [
        ('Alone', 'Alone'),
        ('WithFamily', 'With Family'),
        ('WithCaregiver', 'With Caregiver'),
        ('Institution', 'Institution'),
    ]

    # FK: registered_by_id bigint → CustomUser (worker who registered the senior)
    registered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='registered_seniors',
        db_column='registered_by_id',
    )
    # varchar(100)
    first_name = models.CharField(max_length=100)
    # varchar(100)
    middle_name = models.CharField(max_length=100, blank=True)
    # varchar(100)
    last_name = models.CharField(max_length=100)
    # varchar(10)
    suffix = models.CharField(max_length=10, blank=True)
    # date
    birth_date = models.DateField()
    # varchar(1) — 'M' or 'F'
    sex = models.CharField(max_length=1, choices=SEX_CHOICES)
    # varchar(10)
    civil_status = models.CharField(max_length=10, choices=CIVIL_STATUS_CHOICES, blank=True)
    # varchar(3)
    blood_type = models.CharField(max_length=3, choices=BLOOD_TYPE_CHOICES, blank=True)
    # varchar(15) — ERD says varchar(12) but 'WithCaregiver' is 13 chars; using 15
    living_arrangement = models.CharField(max_length=15, choices=LIVING_ARRANGEMENT_CHOICES, blank=True)
    # varchar(15)
    contact_number = models.CharField(max_length=15, blank=True)
    # UK: osca_id varchar(30)
    osca_id = models.CharField(max_length=30, unique=True, null=True, blank=True)
    # UK: philhealth_number varchar(30)
    philhealth_number = models.CharField(max_length=30, unique=True, null=True, blank=True)
    # varchar(100)
    street_address = models.CharField(max_length=100, blank=True)
    # varchar(100)
    barangay = models.CharField(max_length=100, blank=True)
    # varchar(100)
    city_municipality = models.CharField(max_length=100, blank=True)
    # varchar(100)
    province = models.CharField(max_length=100, blank=True)
    # decimal (latitude)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    # decimal (longitude)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    # varchar(100)
    status = models.CharField(max_length=100, blank=True)
    # date
    status_changed_on = models.DateField(null=True, blank=True)
    # date
    date_of_death = models.DateField(null=True, blank=True)
    # varchar(100)
    transferred_to = models.CharField(max_length=100, blank=True)
    # timestamp
    archived_at = models.DateTimeField(null=True, blank=True)
    # timestamp
    created_at = models.DateTimeField(auto_now_add=True)
    # timestamp
    updated_at = models.DateTimeField(auto_now=True)

    objects = SeniorCitizenQuerySet.as_manager()

    class Meta:
        db_table = 'seniors_seniorcitizen'
        verbose_name = 'Senior Citizen'
        verbose_name_plural = 'Senior Citizens'
        ordering = ['last_name', 'first_name']

    @property
    def age(self):
        """Derived age in years (computed at date_of_death if deceased)."""
        if not self.birth_date:
            return None
        ref = self.date_of_death or date.today()
        return (
            ref.year
            - self.birth_date.year
            - ((ref.month, ref.day) < (self.birth_date.month, self.birth_date.day))
        )

    @property
    def full_name(self):
        parts = [self.first_name, self.middle_name, self.last_name, self.suffix]
        return ' '.join(p.strip() for p in parts if p and p.strip())

    @property
    def is_deceased(self):
        return bool(
            self.date_of_death or (self.status or '').strip().lower() == 'deceased'
        )

    @property
    def is_archived(self):
        return bool(
            self.archived_at or (self.status or '').strip().lower() == 'archived'
        )

    @property
    def is_read_only(self):
        return self.is_deceased or self.is_archived

    @property
    def eligible_for_permanent_delete(self):
        """Archived senior records may only be permanently deleted >= 10 years after archival."""
        if not self.archived_at:
            return False
        return self.archived_at <= timezone.now() - timedelta(days=365 * RETENTION_YEARS)

    def __str__(self):
        return f"{self.last_name}, {self.first_name} {self.middle_name}".strip()


class SeniorCondition(models.Model):
    """
    SENIOR CONDITION entity in ERD.
    Junction table: SeniorCitizen ↔ ChronicCondition (diagnosed with).
    PK: id (bigint), FK: senior_id, FK: condition_id.
    """
    # FK: senior_id bigint
    senior = models.ForeignKey(
        SeniorCitizen,
        on_delete=models.CASCADE,
        related_name='conditions',
        db_column='senior_id',
    )
    # FK: condition_id bigint (note: ERD shows 'biint' — typo for bigint)
    condition = models.ForeignKey(
        ChronicCondition,
        on_delete=models.CASCADE,
        related_name='senior_conditions',
        db_column='condition_id',
    )
    # date
    diagnosed_on = models.DateField(null=True, blank=True)
    # varchar(255)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'seniors_seniorcondition'
        verbose_name = 'Senior Condition'
        verbose_name_plural = 'Senior Conditions'
        unique_together = [('senior', 'condition')]

    def __str__(self):
        return f"{self.senior} – {self.condition}"


class SeniorAssignment(models.Model):
    """
    SENIOR ASSIGNMENT entity in ERD.
    Links a senior to a worker (BHW), tracking who assigned them and whether
    this is the primary assignment.
    PK: id (bigint), FK: senior_id, FK: worker_id, FK: assigned_by_id.
    """
    # FK: senior_id bigint
    senior = models.ForeignKey(
        SeniorCitizen,
        on_delete=models.CASCADE,
        related_name='assignments',
        db_column='senior_id',
    )
    # FK: worker_id bigint → CustomUser (the assigned BHW worker)
    worker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='assigned_seniors',
        db_column='worker_id',
    )
    # FK: assigned_by_id bigint → CustomUser (the MHO admin who did the assignment)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='made_assignments',
        db_column='assigned_by_id',
    )
    # boolean
    is_primary = models.BooleanField(default=False)
    # timestamp
    assigned_at = models.DateTimeField(auto_now_add=True)
    # timestamp (nullable — null means still assigned)
    unassigned_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'seniors_seniorassignment'
        verbose_name = 'Senior Assignment'
        verbose_name_plural = 'Senior Assignments'

    def __str__(self):
        return f"{self.senior} → {self.worker}"


class EmergencyContact(models.Model):
    """
    EMERGENCY CONTACT entity in ERD.
    Stores emergency contact information for a senior citizen.
    PK: id (bigint), FK: senior_id.
    """
    # FK: senior_id bigint
    senior = models.ForeignKey(
        SeniorCitizen,
        on_delete=models.CASCADE,
        related_name='emergency_contacts',
        db_column='senior_id',
    )
    # varchar(200)
    full_name = models.CharField(max_length=200)
    # varchar(100)
    relationship = models.CharField(max_length=100, blank=True)
    # varchar(100)
    phone_number = models.CharField(max_length=100, blank=True)
    # boolean
    is_primary = models.BooleanField(default=False)

    class Meta:
        db_table = 'seniors_emergencycontact'
        verbose_name = 'Emergency Contact'
        verbose_name_plural = 'Emergency Contacts'

    def __str__(self):
        return f"{self.full_name} ({self.relationship}) for {self.senior}"


class SeniorAllergy(models.Model):
    """
    SENIOR ALLERGY entity in ERD.
    Records known allergies for a senior citizen.
    PK: id (bigint), FK: senior_id.
    """
    # FK: senior_id bigint
    senior = models.ForeignKey(
        SeniorCitizen,
        on_delete=models.CASCADE,
        related_name='allergies',
        db_column='senior_id',
    )
    # varchar(100)
    allergen = models.CharField(max_length=100)
    # varchar(100)
    reaction = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = 'seniors_seniorallergy'
        verbose_name = 'Senior Allergy'
        verbose_name_plural = 'Senior Allergies'

    def __str__(self):
        return f"{self.senior} – {self.allergen}"


class SeniorMedication(models.Model):
    """
    SENIOR MEDICATION entity in ERD.
    Records current and past medications for a senior citizen.
    PK: id (bigint), FK: senior_id.
    """
    # FK: senior_id bigint
    senior = models.ForeignKey(
        SeniorCitizen,
        on_delete=models.CASCADE,
        related_name='medications',
        db_column='senior_id',
    )
    # varchar(100)
    name = models.CharField(max_length=100)
    # varchar(100)
    dosage = models.CharField(max_length=100, blank=True)
    # varchar(100)
    frequency = models.CharField(max_length=100, blank=True)
    # date
    started_on = models.DateField(null=True, blank=True)
    # date (null = ongoing medication)
    ended_on = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'seniors_seniormedication'
        verbose_name = 'Senior Medication'
        verbose_name_plural = 'Senior Medications'

    def __str__(self):
        return f"{self.senior} – {self.name} ({self.dosage})"
