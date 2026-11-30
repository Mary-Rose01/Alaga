from django import forms

from apps.accounts.models import CustomUser
from apps.accounts.validators import normalize_ph_phone


class ProfileEditForm(forms.ModelForm):
    """Allows an authenticated user to update only their permitted profile fields."""

    class Meta:
        model = CustomUser
        fields = ('first_name', 'last_name', 'email', 'contact_number')
        widgets = {
            'first_name': forms.TextInput(attrs={'placeholder': 'First name', 'autocomplete': 'given-name'}),
            'last_name': forms.TextInput(attrs={'placeholder': 'Last name', 'autocomplete': 'family-name'}),
            'email': forms.EmailInput(attrs={'placeholder': 'worker@barangay.gov.ph', 'autocomplete': 'email'}),
            'contact_number': forms.TextInput(attrs={'placeholder': '09171234567', 'autocomplete': 'tel'}),
        }

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip()
        if email and CustomUser.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Another account is already using this email address.')
        return email

    def clean_contact_number(self):
        number = (self.cleaned_data.get('contact_number') or '').strip()
        return normalize_ph_phone(number) if number else ''
