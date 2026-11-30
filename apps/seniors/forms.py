from datetime import date

from django import forms

from apps.accounts.validators import normalize_ph_phone

from .models import SeniorCitizen

MAX_SENIOR_AGE = 120


def _age(birth_date):
    today = date.today()
    return today.year - birth_date.year - (
        (today.month, today.day) < (birth_date.month, birth_date.day)
    )


class _SeniorBaseForm(forms.ModelForm):
    class Meta:
        model = SeniorCitizen
        fields = [
            'first_name', 'middle_name', 'last_name', 'suffix', 'birth_date', 'sex',
            'civil_status', 'blood_type', 'living_arrangement', 'contact_number',
            'osca_id', 'philhealth_number', 'street_address', 'barangay',
            'city_municipality', 'province',
        ]
        widgets = {'birth_date': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['barangay'].required = True
        self.fields['sex'].required = True

    def clean_birth_date(self):
        birth_date = self.cleaned_data['birth_date']
        if birth_date > date.today() or _age(birth_date) < 60:
            raise forms.ValidationError('Senior citizens must be at least 60 years old.')
        if _age(birth_date) > MAX_SENIOR_AGE:
            raise forms.ValidationError(f'Please enter a realistic birth date (age must be {MAX_SENIOR_AGE} or younger).')
        return birth_date

    def clean_contact_number(self):
        number = (self.cleaned_data.get('contact_number') or '').strip()
        return normalize_ph_phone(number) if number else ''

    def clean_osca_id(self):
        return (self.cleaned_data.get('osca_id') or '').strip() or None

    def clean_philhealth_number(self):
        return (self.cleaned_data.get('philhealth_number') or '').strip() or None


class SeniorRegistrationForm(_SeniorBaseForm):
    """Registration of a senior citizen record (NOT a user/worker account)."""

    contact_person = forms.CharField(max_length=200, required=False)
    contact_relationship = forms.CharField(max_length=100, required=False)
    contact_phone = forms.CharField(max_length=100, required=False)

    chronic_conditions = forms.CharField(required=False)
    allergies = forms.CharField(required=False)

    consent = forms.BooleanField(
        required=True,
        error_messages={'required': 'Consent must be confirmed before submitting.'},
    )

    def clean_contact_phone(self):
        number = (self.cleaned_data.get('contact_phone') or '').strip()
        return normalize_ph_phone(number) if number else ''


class SeniorEditForm(_SeniorBaseForm):
    """Edit form for an existing active senior citizen with optimistic locking."""
    updated_at_token = forms.CharField(required=False, widget=forms.HiddenInput())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.updated_at:
            self.fields['updated_at_token'].initial = self.instance.updated_at.isoformat()

    def clean(self):
        cleaned = super().clean()
        if self.instance and self.instance.pk and self.instance.updated_at:
            token = (cleaned.get('updated_at_token') or '').strip()
            if token and token != self.instance.updated_at.isoformat():
                raise forms.ValidationError(
                    'This senior record was modified by another user while you were editing. '
                    'Please reload and review the latest values before saving.'
                )
        return cleaned
