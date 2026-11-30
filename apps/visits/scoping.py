"""Visit visibility rules, shared by visits, analytics and dashboard views."""
from apps.seniors.models import SeniorCitizen


def scope_visits(visits, user, include_archived=False):
    """Restrict a HealthVisit queryset to seniors the user may see (default-deny)."""
    qs = visits.filter(senior__in=SeniorCitizen.objects.visible_to(user))
    if not include_archived:
        qs = qs.filter(archived_at__isnull=True)
    return qs
