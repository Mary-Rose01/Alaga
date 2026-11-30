from django.contrib import messages
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .audit import log_action
from .permissions import mho_required

User = get_user_model()


@mho_required
def pending_accounts_view(request):
    """MHO-only list of self-registered accounts awaiting approval."""
    pending = User.objects.filter(is_approved=False, is_active=True).order_by('date_joined')
    return render(request, 'accounts/pending_accounts.html', {'pending': pending})


@mho_required
@require_POST
def account_decision_view(request, pk):
    """Approve or reject (deactivate) a pending account."""
    user = get_object_or_404(User, pk=pk, is_approved=False, is_active=True)
    decision = request.POST.get('decision')
    if decision == 'approve':
        user.is_approved = True
        user.approved_by = request.user
        user.approved_at = timezone.now()
        user.save(update_fields=['is_approved', 'approved_by', 'approved_at'])
        log_action(request.user, 'account.approve', user)
        messages.success(request, f'{user.username} was approved.')
    elif decision == 'reject':
        user.is_active = False
        user.save(update_fields=['is_active'])
        log_action(request.user, 'account.reject', user)
        messages.success(request, f'{user.username} was rejected and deactivated.')
    else:
        messages.error(request, 'Invalid decision.')
    return redirect('pending_accounts')


def csrf_failure_view(request, reason=''):
    """Styled 403 fallback when a stale form tab submits an outdated CSRF token."""
    return render(request, 'errors/csrf_failure.html', {'reason': reason}, status=403)
