from datetime import date
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.audit import log_action
from apps.accounts.pagination import paginate_queryset
from apps.accounts.permissions import (
    approved_required,
    is_mho,
    is_senior_mho,
    mho_required,
    senior_mho_required,
)
from apps.visits.alerts import vital_status
from apps.visits.models import HealthVisit

from .forms import SeniorEditForm, SeniorRegistrationForm
from .models import (
    ChronicCondition,
    EmergencyContact,
    RETENTION_YEARS,
    SeniorAllergy,
    SeniorAssignment,
    SeniorCitizen,
    SeniorCondition,
    SeniorMedication,
)

User = get_user_model()


@approved_required
def senior_list_view(request):
    """Paginated registry of senior citizens scoped to the current user's access rules."""
    seniors = SeniorCitizen.objects.visible_to(request.user).filter(archived_at__isnull=True)

    q = request.GET.get('q', '').strip()
    if q:
        seniors = seniors.filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(osca_id__icontains=q)
        )
    barangay = request.GET.get('barangay', '').strip()
    if barangay:
        seniors = seniors.filter(barangay=barangay)

    barangays = (
        SeniorCitizen.objects.visible_to(request.user)
        .exclude(barangay='')
        .values_list('barangay', flat=True).distinct().order_by('barangay')
    )
    ordered = seniors.order_by('last_name', 'first_name')
    page_obj, pagination_query = paginate_queryset(request, ordered, per_page=15)
    return render(request, 'seniors/senior_list.html', {
        'seniors': page_obj,
        'page_obj': page_obj,
        'pagination_query': pagination_query,
        'total_count': page_obj.paginator.count,
        'search_query': q,
        'selected_barangay': barangay,
        'barangays': barangays,
    })


@approved_required
def senior_detail_view(request, pk):
    """
    Single senior profile page.
    Enforces BHW assigned-only and MHO same-LGU access via SeniorCitizen.objects.visible_to();
    unauthorized users receive 404 so record existence is never leaked.
    """
    senior_qs = (
        SeniorCitizen.objects
        .visible_to(request.user)
        .select_related('registered_by')
        .prefetch_related(
            Prefetch(
                'conditions',
                queryset=SeniorCondition.objects.select_related('condition').order_by(
                    '-diagnosed_on', 'condition__name'
                ),
            ),
            Prefetch(
                'medications',
                queryset=SeniorMedication.objects.order_by('ended_on', '-started_on', 'name'),
            ),
            Prefetch(
                'allergies',
                queryset=SeniorAllergy.objects.order_by('allergen'),
            ),
            Prefetch(
                'emergency_contacts',
                queryset=EmergencyContact.objects.order_by('-is_primary', 'full_name'),
            ),
            Prefetch(
                'assignments',
                queryset=SeniorAssignment.objects.select_related(
                    'worker', 'assigned_by'
                ).order_by('unassigned_at', '-is_primary', '-assigned_at'),
            ),
        )
    )
    senior = get_object_or_404(senior_qs, pk=pk)

    visits_qs = (
        HealthVisit.objects.active()
        .filter(senior=senior)
        .select_related('worker')
        .order_by('-visited_at')
    )
    latest_visit = visits_qs.first()
    vital_tones = vital_status(latest_visit)

    today = date.today()
    overdue_follow_ups = list(
        visits_qs.filter(follow_up_date__lt=today)[:5]
    )

    paginator = Paginator(visits_qs, 5)
    visits_page = paginator.get_page(request.GET.get('page'))

    chart_rows = list(
        HealthVisit.objects.active()
        .filter(senior=senior)
        .order_by('-visited_at')
        .values('visited_at', 'systolic_bp', 'diastolic_bp', 'weight_kg')[:50]
    )
    chart_data = [
        {
            'date': row['visited_at'].strftime('%Y-%m-%d'),
            'label': row['visited_at'].strftime('%b %d, %Y'),
            'systolic': row['systolic_bp'],
            'diastolic': row['diastolic_bp'],
            'weight': float(row['weight_kg']) if row['weight_kg'] is not None else None,
        }
        for row in reversed(chart_rows)
    ]

    all_assignments = list(senior.assignments.all())
    active_assignments = [a for a in all_assignments if a.unassigned_at is None]
    past_assignments = [a for a in all_assignments if a.unassigned_at is not None]

    context = {
        'senior': senior,
        'is_mho': is_mho(request.user),
        'is_senior_mho': is_senior_mho(request.user),
        'latest_visit': latest_visit,
        'vital_tones': vital_tones,
        'overdue_follow_ups': overdue_follow_ups,
        'visits_page': visits_page,
        'total_visits': paginator.count,
        'chart_data': chart_data,
        'conditions': list(senior.conditions.all()),
        'medications': list(senior.medications.all()),
        'allergies': list(senior.allergies.all()),
        'emergency_contacts': list(senior.emergency_contacts.all()),
        'active_assignments': active_assignments,
        'past_assignments': past_assignments,
        'today': today,
    }
    return render(request, 'seniors/senior_detail.html', context)


@approved_required
def senior_register_view(request):
    """Register a senior citizen record (separate from BHW/MHO worker registration)."""
    if request.method == 'POST':
        form = SeniorRegistrationForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            # Server-side double-submit / duplicate person guard
            duplicate = SeniorCitizen.objects.filter(
                first_name__iexact=cd['first_name'].strip(),
                last_name__iexact=cd['last_name'].strip(),
                birth_date=cd['birth_date'],
                archived_at__isnull=True,
            ).first()
            if duplicate:
                form.add_error(
                    None,
                    f'A senior record for {duplicate.full_name} born on {duplicate.birth_date} already exists.',
                )
                messages.error(request, 'Duplicate senior registration prevented.')
                return render(request, 'seniors/senior_register.html', {'form': form})

            with transaction.atomic():
                senior = form.save(commit=False)
                senior.registered_by = request.user
                senior.status = 'Active'
                senior.save()

                for name in [c.strip() for c in cd['chronic_conditions'].split(',') if c.strip()]:
                    condition, _ = ChronicCondition.objects.get_or_create(name=name[:100])
                    SeniorCondition.objects.get_or_create(senior=senior, condition=condition)
                for allergen in [a.strip() for a in cd['allergies'].split(',') if a.strip()]:
                    SeniorAllergy.objects.create(senior=senior, allergen=allergen[:100])
                if cd['contact_person']:
                    EmergencyContact.objects.create(
                        senior=senior,
                        full_name=cd['contact_person'],
                        relationship=cd['contact_relationship'],
                        phone_number=cd['contact_phone'],
                        is_primary=True,
                    )
                if getattr(request.user, 'role', '') == 'BHW':
                    SeniorAssignment.objects.create(
                        senior=senior, worker=request.user,
                        assigned_by=request.user, is_primary=True,
                    )
                log_action(request.user, 'senior.create', senior, {'barangay': senior.barangay})
            messages.success(request, f'{senior} was registered successfully.')
            return redirect('senior_list')
        messages.error(request, 'Please correct the highlighted fields.')
    else:
        form = SeniorRegistrationForm(initial={
            'city_municipality': 'Danao City', 'province': 'Cebu',
        })
    return render(request, 'seniors/senior_register.html', {'form': form})


@approved_required
def senior_edit_view(request, pk):
    """Edit an active senior citizen profile (with optimistic locking)."""
    senior = get_object_or_404(SeniorCitizen.objects.visible_to(request.user), pk=pk)
    if senior.is_read_only:
        messages.error(request, 'Archived or deceased senior records are read-only.')
        return redirect('senior_detail', pk=senior.pk)

    if request.method == 'POST':
        form = SeniorEditForm(request.POST, instance=senior)
        if form.is_valid():
            updated = form.save()
            log_action(request.user, 'senior.update', updated, {'fields': form.changed_data})
            messages.success(request, f'{updated.full_name} was updated.')
            return redirect('senior_detail', pk=updated.pk)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = SeniorEditForm(instance=senior)

    return render(request, 'seniors/senior_edit.html', {'form': form, 'senior': senior})


@mho_required
@require_POST
def senior_archive_view(request, pk):
    """Soft-archive a senior citizen record (MHO only) and close active assignments."""
    senior = get_object_or_404(SeniorCitizen.objects.visible_to(request.user), pk=pk)
    if not senior.is_archived:
        with transaction.atomic():
            now = timezone.now()
            senior.archived_at = now
            senior.status = 'Archived'
            senior.status_changed_on = timezone.localdate()
            senior.save(update_fields=['archived_at', 'status', 'status_changed_on', 'updated_at'])
            SeniorAssignment.objects.filter(
                senior=senior, unassigned_at__isnull=True
            ).update(unassigned_at=now)
            log_action(request.user, 'senior.archive', senior)
        messages.success(request, f'{senior.full_name} was archived.')
    return redirect('senior_detail', pk=senior.pk)


@mho_required
@require_POST
def senior_mark_deceased_view(request, pk):
    """Mark a senior as deceased (MHO only), validate date_of_death, and close active assignments."""
    senior = get_object_or_404(SeniorCitizen.objects.visible_to(request.user), pk=pk)
    raw_date = (request.POST.get('date_of_death') or '').strip()
    try:
        dod = date.fromisoformat(raw_date) if raw_date else timezone.localdate()
    except ValueError:
        messages.error(request, 'Please provide a valid date of death (YYYY-MM-DD).')
        return redirect('senior_detail', pk=senior.pk)

    if dod > timezone.localdate() or dod < senior.birth_date:
        messages.error(request, 'Date of death must be between birth date and today.')
        return redirect('senior_detail', pk=senior.pk)

    with transaction.atomic():
        now = timezone.now()
        senior.date_of_death = dod
        senior.status = 'Deceased'
        senior.status_changed_on = timezone.localdate()
        senior.save(update_fields=['date_of_death', 'status', 'status_changed_on', 'updated_at'])
        SeniorAssignment.objects.filter(
            senior=senior, unassigned_at__isnull=True
        ).update(unassigned_at=now)
        log_action(request.user, 'senior.mark_deceased', senior, {'date_of_death': dod.isoformat()})
    messages.success(request, f'{senior.full_name} marked as deceased.')
    return redirect('senior_detail', pk=senior.pk)


@senior_mho_required
@require_POST
def senior_permanent_delete_view(request, pk):
    """
    Permanently delete an archived senior citizen record.
    Allowed ONLY for superuser MHO admins AND only after >= 10 years of archival.
    """
    senior = get_object_or_404(SeniorCitizen, pk=pk)
    if not senior.eligible_for_permanent_delete:
        messages.error(
            request,
            f'Senior records must be archived for at least {RETENTION_YEARS} years before permanent deletion.',
        )
        return redirect('senior_detail', pk=senior.pk)

    log_action(
        request.user,
        'senior.permanent_delete',
        senior,
        {'full_name': senior.full_name, 'archived_at': senior.archived_at.isoformat()},
    )
    senior.delete()
    messages.success(request, 'Archived senior record permanently deleted after retention period.')
    return redirect('senior_list')


@mho_required
def bhw_workload_view(request):
    """MHO-only workload overview, assignment form, search, and 10-row pagination."""
    visible_active_seniors = SeniorCitizen.objects.visible_to(request.user).active()

    if request.method == 'POST':
        senior_id = request.POST.get('senior_id')
        worker_id = request.POST.get('worker_id')
        try:
            with transaction.atomic():
                senior = visible_active_seniors.select_for_update().get(pk=senior_id)
                worker = User.objects.get(
                    pk=worker_id, role='BHW', is_active=True, is_approved=True,
                )
                SeniorAssignment.objects.filter(
                    senior=senior, unassigned_at__isnull=True
                ).update(unassigned_at=timezone.now())
                assignment = SeniorAssignment.objects.create(
                    senior=senior,
                    worker=worker,
                    assigned_by=request.user,
                    is_primary=True,
                )
                log_action(
                    request.user, 'assignment.create', assignment,
                    {'senior_id': senior.pk, 'worker_id': worker.pk},
                )
            messages.success(request, f'{senior} assigned to {worker.get_full_name() or worker.username}.')
        except (SeniorCitizen.DoesNotExist, User.DoesNotExist, ValueError, TypeError):
            messages.error(request, 'Please select a valid senior citizen and active BHW.')

        # Preserve current pagination page and search query after saving
        redirect_params = {}
        current_page = (request.POST.get('page') or '').strip()
        current_q = (request.POST.get('q') or '').strip()
        if current_page:
            redirect_params['page'] = current_page
        if current_q:
            redirect_params['q'] = current_q
        url = reverse('bhw_workload')
        if redirect_params:
            url = f'{url}?{urlencode(redirect_params)}'
        return redirect(url)

    all_active_assignments = SeniorAssignment.objects.filter(
        unassigned_at__isnull=True,
        senior__in=visible_active_seniors,
    ).select_related('senior', 'worker', 'assigned_by').order_by('worker__last_name', 'senior__last_name', 'senior__first_name')

    workers = User.objects.filter(role='BHW', is_active=True, is_approved=True).annotate(
        active_senior_count=Count(
            'assigned_seniors',
            filter=Q(assigned_seniors__unassigned_at__isnull=True),
            distinct=True,
        )
    ).order_by('last_name', 'first_name')

    assigned_senior_ids = all_active_assignments.values_list('senior_id', flat=True)
    unassigned_seniors = visible_active_seniors.exclude(pk__in=assigned_senior_ids).order_by('last_name', 'first_name')

    # Search assignments by senior (name, OSCA ID, or numeric ID) or BHW (name or username)
    search_query = request.GET.get('q', '').strip()
    filtered_assignments = all_active_assignments
    if search_query:
        q_filter = (
            Q(senior__first_name__icontains=search_query)
            | Q(senior__last_name__icontains=search_query)
            | Q(senior__osca_id__icontains=search_query)
            | Q(worker__first_name__icontains=search_query)
            | Q(worker__last_name__icontains=search_query)
            | Q(worker__username__icontains=search_query)
        )
        if search_query.isdigit():
            q_filter |= Q(senior_id=int(search_query))
        filtered_assignments = filtered_assignments.filter(q_filter)

    page_obj, pagination_query = paginate_queryset(request, filtered_assignments, per_page=10)

    # Full list of eligible seniors for the searchable dropdown (unassigned first, then reassignable)
    dropdown_seniors = [
        {
            'id': s.pk,
            'label': f'{s.last_name}, {s.first_name}',
            'meta': s.osca_id or s.barangay or 'Unassigned',
            'assigned': False,
        }
        for s in unassigned_seniors
    ] + [
        {
            'id': a.senior_id,
            'label': f'{a.senior.last_name}, {a.senior.first_name} (reassign)',
            'meta': f'BHW: {a.worker.get_full_name() or a.worker.username}',
            'assigned': True,
        }
        for a in all_active_assignments
    ]

    preselected_senior = (request.GET.get('senior') or '').strip()

    return render(request, 'seniors/bhw_workload.html', {
        'assignments': page_obj,
        'page_obj': page_obj,
        'pagination_query': pagination_query,
        'search_query': search_query,
        'workers': workers,
        'unassigned_seniors': unassigned_seniors,
        'dropdown_seniors': dropdown_seniors,
        'preselected_senior': preselected_senior,
        'total_workers': workers.count(),
        'total_assignments': all_active_assignments.count(),
        'unassigned_count': unassigned_seniors.count(),
    })
