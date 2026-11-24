from datetime import date, timedelta
from django.contrib.auth.decorators import login_required
from django.db.models import OuterRef, Q, Subquery
from django.utils import timezone
from django.shortcuts import render
from apps.seniors.models import SeniorAssignment, SeniorCitizen
from .models import HealthVisit


@login_required
def health_alerts_view(request):
    """Display existing visit alerts and follow-up dates; does not create data."""
    visits = HealthVisit.objects.select_related('senior', 'worker').filter(
        Q(alert_level__isnull=False) & ~Q(alert_level__exact='')
        | Q(follow_up_date__isnull=False)
    )

    # BHWs only see alerts for seniors currently assigned to them.
    if getattr(request.user, 'role', '') == 'BHW':
        assigned_ids = SeniorAssignment.objects.filter(
            worker=request.user, unassigned_at__isnull=True
        ).values_list('senior_id', flat=True)
        visits = visits.filter(senior_id__in=assigned_ids)

    level = request.GET.get('level', '').strip()
    search = request.GET.get('q', '').strip()
    if level:
        visits = visits.filter(alert_level__iexact=level)
    if search:
        visits = visits.filter(
            Q(senior__first_name__icontains=search)
            | Q(senior__last_name__icontains=search)
            | Q(alert_reasons__icontains=search)
        )

    today = date.today()
    alerts = list(visits.order_by('-visited_at'))
    for item in alerts:
        item.follow_up_overdue = bool(item.follow_up_date and item.follow_up_date < today)

    context = {
        'alerts': alerts,
        'selected_level': level,
        'search_query': search,
        'critical_count': visits.filter(alert_level__iexact='Critical').count(),
        'warning_count': visits.filter(alert_level__iexact='Warning').count(),
        'overdue_count': visits.filter(follow_up_date__lt=today).count(),
    }
    return render(request, 'visits/health_alerts.html', context)


def _visible_senior_ids(user):
    """Seniors a BHW may see (currently assigned); None means unrestricted."""
    if getattr(user, 'role', '') == 'BHW':
        return SeniorAssignment.objects.filter(
            worker=user, unassigned_at__isnull=True
        ).values_list('senior_id', flat=True)
    return None


@login_required
def visit_log_view(request):
    """
    JOIN feature.
    select_related() makes Django emit a single SELECT that JOINs
    visits_healthvisit -> seniors_seniorcitizen (INNER JOIN, senior_id) and
    visits_healthvisit -> accounts_customuser (LEFT OUTER JOIN, worker_id).
    """
    visits = HealthVisit.objects.select_related('senior', 'worker')
    ids = _visible_senior_ids(request.user)
    if ids is not None:
        visits = visits.filter(senior_id__in=ids)

    search = request.GET.get('q', '').strip()
    if search:
        visits = visits.filter(
            Q(senior__first_name__icontains=search)
            | Q(senior__last_name__icontains=search)
            | Q(senior__barangay__icontains=search)
            | Q(worker__username__icontains=search)
        )
    visits = visits.order_by('-visited_at')
    return render(request, 'visits/visit_log.html', {
        'visits': visits[:200],
        'total_visits': visits.count(),
        'search_query': search,
        'join_sql': str(visits.query),
    })


@login_required
def overdue_visits_view(request):
    """
    SUBQUERY feature: seniors with no health visit in the last N days.
    Inner query : visits since the cutoff -> senior_id values.
    Outer query : seniors whose id is NOT IN the inner result.
    A correlated Subquery (OuterRef) also annotates each senior's last visit.
    """
    try:
        days = max(1, int(request.GET.get('days', 30)))
    except ValueError:
        days = 30
    cutoff = timezone.now() - timedelta(days=days)

    recent_visits = HealthVisit.objects.filter(visited_at__gte=cutoff).values('senior_id')  # inner
    last_visit = (
        HealthVisit.objects.filter(senior=OuterRef('pk'))
        .order_by('-visited_at').values('visited_at')[:1]
    )
    seniors = (
        SeniorCitizen.objects
        .filter(archived_at__isnull=True, date_of_death__isnull=True)
        .exclude(id__in=Subquery(recent_visits))  # outer
        .annotate(last_visit=Subquery(last_visit))
        .order_by('last_visit', 'last_name')
    )
    ids = _visible_senior_ids(request.user)
    if ids is not None:
        seniors = seniors.filter(pk__in=ids)

    now = timezone.now()
    rows = list(seniors)
    for s in rows:
        s.days_since = (now - s.last_visit).days if s.last_visit else None
    return render(request, 'visits/overdue_visits.html', {
        'seniors': rows,
        'days': days,
        'subquery_sql': str(seniors.query),
    })
