from django import forms
from django.utils import timezone

from .models import HealthVisit


class HealthVisitForm(forms.ModelForm):
    updated_at_token = forms.CharField(required=False, widget=forms.HiddenInput())

    class Meta:
        model = HealthVisit
        fields = [
            'visited_at', 'visit_type', 'visit_location',
            'systolic_bp', 'diastolic_bp', 'weight_kg', 'height_cm',
            'pulse_rate', 'respiratory_rate', 'temperature_c',
            'oxygen_saturation', 'blood_glucose_mgdl', 'glucose_type',
            'pain_score', 'mobility', 'fell_recently',
            'symptoms', 'notes', 'referred_to', 'follow_up_date',
        ]
        widgets = {
            'visited_at': forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'}),
            'follow_up_date': forms.DateInput(attrs={'type': 'date'}),
            'symptoms': forms.Textarea(attrs={'rows': 2}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.updated_at:
            self.fields['updated_at_token'].initial = self.instance.updated_at.isoformat()

    def clean_visited_at(self):
        visited_at = self.cleaned_data['visited_at']
        if visited_at and visited_at > timezone.now():
            raise forms.ValidationError('Visit date/time cannot be in the future.')
        return visited_at

    def clean(self):
        cleaned = super().clean()
        sbp = cleaned.get('systolic_bp')
        dbp = cleaned.get('diastolic_bp')
        if sbp is not None and dbp is not None and sbp <= dbp:
            self.add_error('systolic_bp', 'Systolic BP must be greater than diastolic BP.')

        # Optimistic concurrency check on edits
        if self.instance and self.instance.pk and self.instance.updated_at:
            token = (cleaned.get('updated_at_token') or '').strip()
            if token and token != self.instance.updated_at.isoformat():
                raise forms.ValidationError(
                    'This visit was modified by another user while you were editing. '
                    'Please reload and review the latest values before saving.'
                )
        return cleaned
