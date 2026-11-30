from datetime import date, timedelta

from django.db.models import Count
from django.db.models.functions import TruncMonth
from django.shortcuts import render

from apps.accounts.pagination import paginate_queryset
from apps.accounts.permissions import approved_required
from apps.seniors.models import SeniorCitizen, SeniorCondition
from apps.visits.models import HealthVisit
from apps.visits.scoping import scope_visits


def _age_on(birth_date, ref):
    return ref.year - birth_date.year - ((ref.month, ref.day) < (birth_date.month, birth_date.day))


@approved_required
def reports_view(request):
    """Read-only reports computed from the current ALAGA database (role-scoped)."""
    all_visible = SeniorCitizen.objects.visible_to(request.user)
    seniors = all_visible.active()
    visits = scope_visits(HealthVisit.objects.select_related('senior', 'worker'), request.user)

    today = date.today()
    age_counts = {'60–69': 0, '70–79': 0, '80–89': 0, '90+': 0}
    for birth_date in seniors.values_list('birth_date', flat=True):
        age = _age_on(birth_date, today)
        if age >= 90:
            age_counts['90+'] += 1
        elif age >= 80:
            age_counts['80–89'] += 1
        elif age >= 70:
            age_counts['70–79'] += 1
        elif age >= 60:
            age_counts['60–69'] += 1

    barangay_data = list(
        seniors.values('barangay').annotate(total=Count('id', distinct=True)).order_by('-total')[:8]
    )
    for row in barangay_data:
        row['barangay'] = row['barangay'] or 'Not specified'

    condition_data = list(
        SeniorCondition.objects.filter(senior__in=seniors)
        .values('condition__name').annotate(total=Count('senior_id', distinct=True))
        .order_by('-total')[:8]
    )

    monthly_visits = list(
        visits.filter(visited_at__date__gte=today - timedelta(days=180))
        .annotate(month=TruncMonth('visited_at'))
        .values('month').annotate(total=Count('id')).order_by('month')
    )

    recent_visits_page, pagination_query = paginate_queryset(
        request, visits.order_by('-visited_at'), per_page=15
    )

    context = {
        'total_seniors': seniors.count(),
        'inactive_seniors': all_visible.count() - seniors.count(),
        'total_visits': visits.count(),
        'male_count': seniors.filter(sex='M').count(),
        'female_count': seniors.filter(sex='F').count(),
        'age_counts': age_counts,
        'barangay_data': barangay_data,
        'condition_data': condition_data,
        'monthly_visits': monthly_visits,
        'recent_visits': recent_visits_page,
        'page_obj': recent_visits_page,
        'pagination_query': pagination_query,
    }
    return render(request, 'analytics/reports.html', context)
