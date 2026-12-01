from datetime import timedelta
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, OuterRef, Subquery
from django.shortcuts import render
from django.utils import timezone

from apps.accounts.permissions import VALID_ROLES
from apps.seniors.models import SeniorCitizen
from apps.visits.models import HealthVisit
from apps.visits.scoping import scope_visits

User = get_user_model()


@login_required
def home_view(request):
    user = request.user
    if getattr(user, 'role', '') not in VALID_ROLES:
        raise PermissionDenied

    # Accounts awaiting MHO approval only see basic information.
    if not user.is_approved:
        return render(request, 'home/home.html', {'pending_approval': True})

    today = timezone.localdate()
    seniors = SeniorCitizen.objects.visible_to(user).active()
    visits = scope_visits(
        HealthVisit.objects.select_related('senior', 'worker'), user
    ).filter(senior__archived_at__isnull=True, senior__date_of_death__isnull=True)

    # Only each senior's most recent active visit decides their current alert / follow-up.
    latest_id = (
        HealthVisit.objects.filter(senior=OuterRef('senior'), archived_at__isnull=True)
        .order_by('-visited_at', '-id').values('id')[:1]
    )
    latest_visits = visits.filter(id=Subquery(latest_id))

    attention = []
    for v in latest_visits.filter(alert_level__iregex=r'^(critical|warning)$').order_by('-visited_at')[:50]:
        attention.append(SimpleNamespace(
            first_name=v.senior.first_name, last_name=v.senior.last_name,
            barangay=v.senior.barangay, alert_level=v.alert_level.lower(),
            rank=0 if v.alert_level.lower() == 'critical' else 1,
        ))
    attention.sort(key=lambda s: s.rank)

    upcoming = []
    followups = latest_visits.filter(
        follow_up_date__isnull=False, follow_up_date__lte=today + timedelta(days=7)
    ).order_by('follow_up_date')[:5]
    for v in followups:
        upcoming.append(SimpleNamespace(
            follow_up_date=v.follow_up_date, senior=v.senior,
            reason=v.alert_reasons or v.visit_type or 'Follow-up visit',
            status='overdue' if v.follow_up_date < today else 'upcoming',
        ))

    context = {
        'now_date': today.strftime('%A, %B %d, %Y'),
        'total_seniors': seniors.count(),
        'visits_this_month': visits.filter(
            visited_at__year=today.year, visited_at__month=today.month
        ).count(),
        'overdue_followups': latest_visits.filter(follow_up_date__lt=today).count(),
        'attention_seniors': attention[:5],
        'recent_visits': visits.order_by('-visited_at')[:5],
        'upcoming_followups': upcoming,
    }

    if user.role == 'MHO':
        context['active_bhws'] = User.objects.filter(
            role='BHW', is_active=True, is_approved=True,
            assigned_seniors__unassigned_at__isnull=True,
        ).distinct().count()
        rows = list(
            seniors.values('barangay').annotate(total=Count('id', distinct=True)).order_by('-total')[:6]
        )
        peak = max((r['total'] for r in rows), default=0)
        for r in rows:
            r['barangay'] = r['barangay'] or 'Not specified'
            r['pct'] = round(r['total'] * 100 / peak) if peak else 0
        context['barangay_data'] = rows

    return render(request, 'home/home.html', context)
