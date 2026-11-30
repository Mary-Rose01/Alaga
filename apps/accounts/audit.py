"""Audit logging helper for recording sensitive state changes."""
from apps.accounts.models import AuditLog


def log_action(actor, action, target=None, changes=None):
    """Record an append-only audit entry without storing sensitive credentials."""
    user = actor if (actor and getattr(actor, 'is_authenticated', False)) else None
    AuditLog.objects.create(
        actor=user,
        username=user.username if user else '',
        action=action,
        target_model=target.__class__.__name__ if target is not None else '',
        target_id=str(target.pk) if (target is not None and getattr(target, 'pk', None) is not None) else '',
        changes=changes or {},
    )
