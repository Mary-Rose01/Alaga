from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.audit import log_action
from apps.accounts.pagination import paginate_queryset
from apps.accounts.permissions import approved_required, is_mho, mho_required, senior_mho_required
from apps.seniors.models import SeniorCitizen

from .alerts import evaluate_visit_alerts
from .forms import HealthVisitForm
from .models import HealthVisit, RETENTION_YEARS
from .scoping import scope_visits

MAX_OVERDUE_DAYS = 3650


def _scope_visits(visits, user, include_archived=False):
    """Apply reusable SeniorCitizen visibility rules to a HealthVisit queryset."""
    return scope_visits(visits, user, include_archived=include_archived)


@approved_required
def health_alerts_view(request):
    """Display active visit alerts and follow-up dates."""
    visits = _scope_visits(
        HealthVisit.objects.select_related('senior', 'worker').filter(
            senior__archived_at__isnull=True,
            senior__date_of_death__isnull=True,
        ).filter(
            Q(alert_level__isnull=False) & ~Q(alert_level__exact='')
            | Q(follow_up_date__isnull=False)
        ),
        request.user,
    )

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

    today = timezone.localdate()
    ordered = visits.order_by('-visited_at')
    page_obj, pagination_query = paginate_queryset(request, ordered, per_page=15)
    alerts = list(page_obj)
    for item in alerts:
        item.follow_up_overdue = bool(item.follow_up_date and item.follow_up_date < today)

    context = {
        'alerts': alerts,
        'page_obj': page_obj,
        'pagination_query': pagination_query,
        'selected_level': level,
        'search_query': search,
        'critical_count': visits.filter(alert_level__iexact='Critical').count(),
        'warning_count': visits.filter(alert_level__iexact='Warning').count(),
        'overdue_count': visits.filter(follow_up_date__lt=today).count(),
    }
    return render(request, 'visits/health_alerts.html', context)


@approved_required
def visit_log_view(request):
    """Paginated visit log scoped to the current user's access rules (15 rows/page)."""
    visits = _scope_visits(
        HealthVisit.objects.select_related('senior', 'worker'),
        request.user,
    )

    search = request.GET.get('q', '').strip()
    if search:
        visits = visits.filter(
            Q(senior__first_name__icontains=search)
            | Q(senior__last_name__icontains=search)
            | Q(senior__barangay__icontains=search)
            | Q(worker__username__icontains=search)
        )
    visits = visits.order_by('-visited_at')
    page_obj, pagination_query = paginate_queryset(request, visits, per_page=15)
    return render(request, 'visits/visit_log.html', {
        'visits': page_obj,
        'page_obj': page_obj,
        'pagination_query': pagination_query,
        'total_visits': page_obj.paginator.count,
        'search_query': search,
    })


@approved_required
def overdue_visits_view(request):
    """Active seniors with no active health visit in the last N days (15 rows/page)."""
    try:
        days = min(max(1, int(request.GET.get('days', 30))), MAX_OVERDUE_DAYS)
    except (ValueError, TypeError, OverflowError):
        days = 30
    cutoff = timezone.now() - timedelta(days=days)

    recent_visits = HealthVisit.objects.active().filter(visited_at__gte=cutoff).values('senior_id')
    last_visit = (
        HealthVisit.objects.active()
        .filter(senior=OuterRef('pk'))
        .order_by('-visited_at').values('visited_at')[:1]
    )
    seniors = (
        SeniorCitizen.objects
        .visible_to(request.user)
        .active()
        .exclude(id__in=Subquery(recent_visits))
        .annotate(last_visit=Subquery(last_visit))
        .order_by('last_visit', 'last_name')
    )

    page_obj, pagination_query = paginate_queryset(request, seniors, per_page=15)
    now = timezone.now()
    rows = list(page_obj)
    for s in rows:
        s.days_since = (now - s.last_visit).days if s.last_visit else None
    return render(request, 'visits/overdue_visits.html', {
        'seniors': rows,
        'page_obj': page_obj,
        'pagination_query': pagination_query,
        'total_overdue': page_obj.paginator.count,
        'days': days,
    })


@approved_required
def visit_create_view(request, senior_pk):
    """Record a new health visit for an active senior visible to the user."""
    senior = get_object_or_404(SeniorCitizen.objects.visible_to(request.user), pk=senior_pk)
    if senior.is_read_only:
        messages.error(request, 'Cannot record a health visit for an archived or deceased senior.')
        return redirect('senior_detail', pk=senior.pk)

    if request.method == 'POST':
        form = HealthVisitForm(request.POST)
        if form.is_valid():
            visit = form.save(commit=False)
            visit.senior = senior
            visit.worker = request.user
            level, reasons = evaluate_visit_alerts(visit)
            visit.alert_level = level
            visit.alert_reasons = reasons
            visit.save()
            log_action(request.user, 'visit.create', visit, {'senior_id': senior.pk, 'alert_level': level})
            messages.success(request, f'Health visit recorded for {senior.full_name}.')
            return redirect('senior_detail', pk=senior.pk)
        messages.error(request, 'Please correct the highlighted fields.')
    else:
        form = HealthVisitForm(initial={'visited_at': timezone.localtime().strftime('%Y-%m-%dT%H:%M')})

    return render(request, 'visits/visit_form.html', {
        'form': form,
        'senior': senior,
        'is_edit': False,
    })


@approved_required
def visit_edit_view(request, pk):
    """Edit an active health visit (creator or MHO only) with optimistic concurrency check."""
    visit = get_object_or_404(
        _scope_visits(HealthVisit.objects.select_related('senior', 'worker'), request.user),
        pk=pk,
    )
    if not (is_mho(request.user) or visit.worker_id == request.user.pk):
        raise PermissionDenied
    if visit.senior.is_read_only:
        messages.error(request, 'Cannot edit visits for an archived or deceased senior.')
        return redirect('senior_detail', pk=visit.senior_id)

    if request.method == 'POST':
        form = HealthVisitForm(request.POST, instance=visit)
        if form.is_valid():
            updated = form.save(commit=False)
            level, reasons = evaluate_visit_alerts(updated)
            updated.alert_level = level
            updated.alert_reasons = reasons
            updated.save()
            log_action(request.user, 'visit.update', updated, {'senior_id': visit.senior_id})
            messages.success(request, 'Health visit updated.')
            return redirect('senior_detail', pk=visit.senior_id)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = HealthVisitForm(instance=visit)

    return render(request, 'visits/visit_form.html', {
        'form': form,
        'senior': visit.senior,
        'visit': visit,
        'is_edit': True,
    })


@mho_required
@require_POST
def visit_archive_view(request, pk):
    """Soft-archive a health visit (MHO only). Records are retained for 10 years."""
    visit = get_object_or_404(
        _scope_visits(HealthVisit.objects.select_related('senior'), request.user),
        pk=pk,
    )
    visit.archived_at = timezone.now()
    visit.save(update_fields=['archived_at', 'updated_at'])
    log_action(request.user, 'visit.archive', visit, {'senior_id': visit.senior_id})
    messages.success(request, f'Health visit #{visit.pk} was archived.')
    return redirect('senior_detail', pk=visit.senior_id)


@senior_mho_required
@require_POST
def visit_permanent_delete_view(request, pk):
    """
    Permanently delete an archived health visit.
    Allowed ONLY for superuser MHO admins AND only after >= 10 years of archival.
    """
    visit = get_object_or_404(HealthVisit.objects.select_related('senior'), pk=pk)
    if not visit.eligible_for_permanent_delete:
        messages.error(
            request,
            f'Health visits must be archived for at least {RETENTION_YEARS} years before permanent deletion.',
        )
        return redirect('senior_detail', pk=visit.senior_id)

    senior_id = visit.senior_id
    log_action(
        request.user,
        'visit.permanent_delete',
        visit,
        {'senior_id': senior_id, 'archived_at': visit.archived_at.isoformat()},
    )
    visit.delete()
    messages.success(request, 'Archived health visit permanently deleted after retention period.')
    return redirect('senior_detail', pk=senior_id)
