from datetime import date

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.visits.models import HealthVisit

from .forms import SeniorRegistrationForm
from .models import (
    ChronicCondition, EmergencyContact, SeniorAllergy, SeniorAssignment,
    SeniorCitizen, SeniorCondition, SeniorMedication,
)

User = get_user_model()


def is_mho(user):
    return user.is_authenticated and getattr(user, 'role', '') == 'MHO'


def _vital_status(visit):
    """Return alert-level CSS tone ('normal'|'warning'|'critical'|'muted') for each latest vital."""
    if not visit:
        return {k: 'muted' for k in ('bp', 'weight', 'bmi', 'glucose', 'pain')}

    # Blood pressure
    sys_bp, dia_bp = visit.systolic_bp, visit.diastolic_bp
    if sys_bp is None and dia_bp is None:
        bp_tone = 'muted'
    elif (sys_bp is not None and sys_bp >= 160) or (dia_bp is not None and dia_bp >= 100):
        bp_tone = 'critical'
    elif (
        (sys_bp is not None and (sys_bp >= 140 or sys_bp < 90))
        or (dia_bp is not None and dia_bp >= 90)
    ):
        bp_tone = 'warning'
    else:
        bp_tone = 'normal'

    # Weight
    weight_tone = 'normal' if visit.weight_kg is not None else 'muted'

    # BMI
    bmi_val = visit.bmi
    if bmi_val is None:
        bmi_tone = 'muted'
    elif bmi_val < 16.0 or bmi_val >= 35.0:
        bmi_tone = 'critical'
    elif bmi_val < 18.5 or bmi_val >= 25.0:
        bmi_tone = 'warning'
    else:
        bmi_tone = 'normal'

    # Blood glucose
    glu = visit.blood_glucose_mgdl
    if glu is None:
        glu_tone = 'muted'
    elif glu >= 200 or glu < 70:
        glu_tone = 'critical'
    elif glu >= 140 or (visit.glucose_type == 1 and glu >= 126):
        glu_tone = 'warning'
    else:
        glu_tone = 'normal'

    # Pain score (0-10)
    pain = visit.pain_score
    if pain is None:
        pain_tone = 'muted'
    elif pain >= 7:
        pain_tone = 'critical'
    elif pain >= 4:
        pain_tone = 'warning'
    else:
        pain_tone = 'normal'

    return {
        'bp': bp_tone,
        'weight': weight_tone,
        'bmi': bmi_tone,
        'glucose': glu_tone,
        'pain': pain_tone,
    }


@login_required
def senior_list_view(request):
    """Registry of senior citizens scoped to the current user's access rules."""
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
        SeniorCitizen.objects.exclude(barangay='')
        .values_list('barangay', flat=True).distinct().order_by('barangay')
    )
    return render(request, 'seniors/senior_list.html', {
        'seniors': seniors.order_by('last_name', 'first_name'),
        'search_query': q,
        'selected_barangay': barangay,
        'barangays': barangays,
    })


@login_required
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
        HealthVisit.objects
        .filter(senior=senior)
        .select_related('worker')
        .order_by('-visited_at')
    )
    latest_visit = visits_qs.first()
    vital_tones = _vital_status(latest_visit)

    today = date.today()
    overdue_follow_ups = list(
        visits_qs.filter(follow_up_date__lt=today)[:5]
    )

    paginator = Paginator(visits_qs, 5)
    visits_page = paginator.get_page(request.GET.get('page'))

    chart_rows = list(
        HealthVisit.objects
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


@login_required
def senior_register_view(request):
    """Register a senior citizen record (separate from BHW/MHO worker registration)."""
    if request.method == 'POST':
        form = SeniorRegistrationForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                senior = form.save(commit=False)
                senior.registered_by = request.user
                senior.status = 'Active'
                senior.save()

                cd = form.cleaned_data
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
                # A BHW who registers a senior becomes their primary worker.
                if getattr(request.user, 'role', '') == 'BHW':
                    SeniorAssignment.objects.create(
                        senior=senior, worker=request.user,
                        assigned_by=request.user, is_primary=True,
                    )
            messages.success(request, f'{senior} was registered successfully.')
            return redirect('senior_list')
        messages.error(request, 'Please correct the highlighted fields.')
    else:
        form = SeniorRegistrationForm(initial={
            'city_municipality': 'Danao City', 'province': 'Cebu',
        })
    return render(request, 'seniors/senior_register.html', {'form': form})


@login_required
@user_passes_test(is_mho)
def bhw_workload_view(request):
    """MHO-only workload overview and assignment form using existing tables."""
    if request.method == 'POST':
        senior_id = request.POST.get('senior_id')
        worker_id = request.POST.get('worker_id')
        try:
            senior = SeniorCitizen.objects.get(pk=senior_id)
            worker = User.objects.get(pk=worker_id, role='BHW', is_active=True)
            with transaction.atomic():
                # Close any current assignment for this senior before reassigning.
                SeniorAssignment.objects.filter(
                    senior=senior, unassigned_at__isnull=True
                ).update(unassigned_at=timezone.now())
                SeniorAssignment.objects.create(
                    senior=senior,
                    worker=worker,
                    assigned_by=request.user,
                    is_primary=True,
                )
            messages.success(request, f'{senior} assigned to {worker.get_full_name() or worker.username}.')
        except (SeniorCitizen.DoesNotExist, User.DoesNotExist, ValueError, TypeError):
            messages.error(request, 'Please select a valid senior citizen and active BHW.')
        return redirect('bhw_workload')

    active_assignments = SeniorAssignment.objects.filter(
        unassigned_at__isnull=True
    ).select_related('senior', 'worker', 'assigned_by').order_by('worker__last_name', 'senior__last_name')

    workers = User.objects.filter(role='BHW', is_active=True).annotate(
        active_senior_count=Count(
            'assigned_seniors',
            filter=Q(assigned_seniors__unassigned_at__isnull=True),
            distinct=True,
        )
    ).order_by('last_name', 'first_name')

    assigned_senior_ids = active_assignments.values_list('senior_id', flat=True)
    unassigned_seniors = SeniorCitizen.objects.exclude(pk__in=assigned_senior_ids).order_by('last_name', 'first_name')

    return render(request, 'seniors/bhw_workload.html', {
        'assignments': active_assignments,
        'workers': workers,
        'unassigned_seniors': unassigned_seniors,
        'total_workers': workers.count(),
        'total_assignments': active_assignments.count(),
        'unassigned_count': unassigned_seniors.count(),
    })
