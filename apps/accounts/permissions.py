"""Shared access-control helpers (default-deny)."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

VALID_ROLES = ('BHW', 'MHO')


def is_mho(user):
    return (
        user.is_authenticated
        and getattr(user, 'role', '') == 'MHO'
        and getattr(user, 'is_approved', False)
    )


def has_data_access(user):
    """Approved BHW/MHO accounts may see senior/visit data."""
    return (
        user.is_authenticated
        and getattr(user, 'role', '') in VALID_ROLES
        and getattr(user, 'is_approved', False)
    )


def approved_required(view):
    """
    Login + valid role + MHO approval.
    - Unknown role  -> 403
    - Unapproved    -> redirected to the dashboard with a pending notice
    """
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        user = request.user
        if getattr(user, 'role', '') not in VALID_ROLES:
            raise PermissionDenied
        if not getattr(user, 'is_approved', False):
            messages.warning(
                request,
                'Your account is awaiting approval by the Municipal Health Office. '
                'You can view basic information only until it is approved.',
            )
            return redirect('home')
        return view(request, *args, **kwargs)
    return wrapper


def is_senior_mho(user):
    """High-privilege MHO (superuser + approved MHO) allowed to permanently delete >=10yr archived records."""
    return is_mho(user) and getattr(user, 'is_superuser', False)


def mho_required(view):
    """Approved MHO only; everyone else gets 403."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not is_mho(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def senior_mho_required(view):
    """Approved superuser MHO only (for permanent deletion after retention period)."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not is_senior_mho(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper
