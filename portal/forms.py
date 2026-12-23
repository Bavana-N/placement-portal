import os

from django import forms
from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from .models import Application, ContactMessage, Job, Profile


class RegisterForm(UserCreationForm):
    first_name = forms.CharField(max_length=100, required=True)
    last_name = forms.CharField(max_length=100, required=False)
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'username', 'email', 'password1', 'password2']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})


class ApplicationForm(forms.ModelForm):
    resume = forms.FileField(
    required=False,
    widget=forms.ClearableFileInput(attrs={'class': 'form-control'})
    )
    class Meta:
        model = Application
        fields = ['full_name', 'email', 'phone', 'resume', 'cover_letter']
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your full name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'you@example.com'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '10-digit phone number'}),
            'resume': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'cover_letter': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Tell us why you are a great fit...'}),
        }


class ContactForm(forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ['name', 'email', 'subject', 'message']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your Name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email Address'}),
            'subject': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Subject'}),
            'message': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Your Message'}),
        }


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = [
            'phone',
            'graduation_year',
            'college',
            'course',
            'resume',
            'profile_picture',
        ]

        widgets = {
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'graduation_year': forms.NumberInput(attrs={'class': 'form-control'}),
            'college': forms.TextInput(attrs={'class': 'form-control'}),
            'course': forms.TextInput(attrs={'class': 'form-control'}),
            'resume': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'profile_picture': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }


class ResumeAnalysisForm(forms.Form):
    resume_file = forms.FileField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': '.pdf,.docx'}),
    )
    use_profile_resume = forms.BooleanField(
        required=False,
        initial=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
    target_job = forms.ModelChoiceField(
        queryset=Job.objects.filter(is_active=True).select_related('company'),
        required=False,
        empty_label='General Placement Readiness (Optional: pick a PlacePro job)',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    target_role = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Backend Python Developer, Data Analyst',
        }),
    )
    job_description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 4,
            'placeholder': 'Optional: paste a custom job description or comma-separated required skills...',
        }),
    )

    def __init__(self, *args, profile=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.profile = profile

    def clean_resume_file(self):
        uploaded = self.cleaned_data.get('resume_file')
        if not uploaded:
            return uploaded

        ext = os.path.splitext(uploaded.name)[1].lower()
        if ext not in ('.pdf', '.docx'):
            raise forms.ValidationError('Only PDF (.pdf) and Word (.docx) files are allowed.')

        max_mb = getattr(settings, 'RESUME_MAX_UPLOAD_MB', 5)
        if uploaded.size > max_mb * 1024 * 1024:
            raise forms.ValidationError(f'File size must not exceed {max_mb} MB.')

        return uploaded

    def clean(self):
        cleaned = super().clean()
        uploaded = cleaned.get('resume_file')
        use_profile = cleaned.get('use_profile_resume')

        if not uploaded and not use_profile:
            raise forms.ValidationError('Please upload a PDF/DOCX resume or choose your saved profile resume.')

        if not uploaded and use_profile:
            if not self.profile or not self.profile.resume:
                raise forms.ValidationError('No saved resume was found in your profile. Please upload a PDF or DOCX file.')

        return cleaned