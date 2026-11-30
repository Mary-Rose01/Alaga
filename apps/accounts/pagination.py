"""Shared server-side pagination helper for ALAGA data tables."""
from django.core.paginator import Paginator


def paginate_queryset(request, items, per_page=15, param='page'):
    """
    Paginate a queryset or sequence dynamically and return (page_obj, query_string).
    - Invalid or out-of-range page numbers automatically resolve to the nearest valid page.
    - Existing GET filters (q, days, level, barangay, etc.) are preserved in query_string.
    """
    paginator = Paginator(items, per_page)
    page_obj = paginator.get_page(request.GET.get(param))

    params = request.GET.copy()
    params.pop(param, None)
    query_string = params.urlencode()
    return page_obj, query_string
