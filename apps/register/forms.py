from django import forms
from django.contrib.auth.password_validation import validate_password

from apps.accounts.models import CustomUser
from apps.accounts.validators import normalize_ph_phone


class CustomUserCreationForm(forms.ModelForm):
    """
    Public self-registration. Always creates an unapproved BHW account:
    the role cannot be chosen by the visitor, and data access is granted only
    after a Municipal Health Office (MHO) admin approves the account.
    """
    password = forms.CharField(widget=forms.PasswordInput)
    confirm_password = forms.CharField(widget=forms.PasswordInput, label="Confirm Password")

    class Meta:
        model = CustomUser
        fields = ('username', 'email', 'contact_number', 'password')

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip()
        if email and CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def clean_contact_number(self):
        number = (self.cleaned_data.get('contact_number') or '').strip()
        return normalize_ph_phone(number) if number else ''

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        if password and password != cleaned_data.get("confirm_password"):
            self.add_error('confirm_password', "Passwords do not match.")
        elif password:
            candidate = CustomUser(
                username=cleaned_data.get('username', ''),
                email=cleaned_data.get('email', ''),
            )
            try:
                validate_password(password, candidate)
            except forms.ValidationError as exc:
                self.add_error('password', exc)
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        user.role = 'BHW'
        user.is_approved = False
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
        return user
