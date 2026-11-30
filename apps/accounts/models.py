# pyrefly: ignore [missing-import]
from django.contrib.auth.models import AbstractUser
# pyrefly: ignore [missing-import]
from django.db import models


class CustomUser(AbstractUser):
    """
    Extended user model (CUSTOMUSER in ERD).
    Inherits: id (PK/bigint), username (UK/varchar150), email (varchar254),
    password (varchar150), first_name (varchar150), last_name (varchar150),
    is_active (boolean), is_staff (boolean), is_superuser (boolean),
    last_login (timestamp), date_joined (timestamp).
    Added: contact_number, role.
    """
    ROLE_CHOICES = (
        ('BHW', 'Barangay Health Worker'),
        ('MHO', 'Municipal Health Office Admin'),
    )
    # ERD: role varchar(25)
    role = models.CharField(max_length=25, choices=ROLE_CHOICES, default='BHW')
    # ERD: contact_number varchar(15)
    contact_number = models.CharField(max_length=15, blank=True)
    # Self-registered accounts stay unapproved (basic info only) until an MHO
    # approves them. Accounts created by admins/createsuperuser default to approved.
    is_approved = models.BooleanField(default=True)
    approved_by = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='approved_accounts',
    )
    approved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.first_name} {self.last_name} - {self.get_role_display()}"


class AuditLog(models.Model):
    """
    Append-only audit log for sensitive create/update/archive/delete/approval actions.
    Never stores passwords. Supports unlimited entries per user.
    """
    actor = models.ForeignKey(
        'accounts.CustomUser',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_entries',
    )
    username = models.CharField(max_length=150, blank=True, db_index=True)
    action = models.CharField(max_length=64, default='action', db_index=True)
    target_model = models.CharField(max_length=64, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        db_table = 'accounts_auditlog'
        verbose_name = 'Audit Log'
        verbose_name_plural = 'Audit Logs'
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f"AuditLog [{self.pk}] {self.action} by {self.username or 'system'}"