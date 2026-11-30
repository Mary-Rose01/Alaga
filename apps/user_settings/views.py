from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.sessions.models import Session
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.audit import log_action

PREF_KEYS = ('critical_alerts', 'daily_summaries', 'high_contrast')


@login_required
def settings_view(request):
    prefs = request.session.get('user_prefs', {
        'critical_alerts': True,
        'daily_summaries': True,
        'high_contrast': False,
    })
    if request.method == 'POST':
        prefs = {k: request.POST.get(k) == 'on' for k in PREF_KEYS}
        request.session['user_prefs'] = prefs
        messages.success(request, 'Your preferences have been saved.')
        return redirect('settings')
    return render(request, 'user_settings/settings.html', {'user': request.user, 'prefs': prefs})


@login_required
@require_POST
def sign_out_everywhere_view(request):
    """Invalidate every active Django session belonging to the current user."""
    uid = str(request.user.pk)
    removed = 0
    for session in Session.objects.filter(expire_date__gte=timezone.now()):
        data = session.get_decoded()
        if str(data.get('_auth_user_id', '')) == uid:
            session.delete()
            removed += 1
    log_action(request.user, 'session.sign_out_everywhere', request.user, {'sessions_cleared': removed})
    logout(request)
    messages.info(request, 'You have been signed out of all active sessions.')
    return redirect('login')
