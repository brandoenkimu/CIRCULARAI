from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from .models import normalise_phone, AREAS

U = get_user_model()
SELF_ROLES = [
    ('generator', 'Waste generator'),
    ('collector', 'Collector'),
    ('buyer', 'Recycler / buyer'),
    ('manufacturer', 'Manufacturer / firm'),
]  # staff roles are never self-assigned


class SignupForm(forms.Form):
    name = forms.CharField(min_length=3, max_length=80)
    email = forms.EmailField()
    phone = forms.CharField(required=False)
    role = forms.ChoiceField(choices=SELF_ROLES)
    area = forms.ChoiceField(choices=[(a, a) for a in AREAS], required=False)
    password = forms.CharField(widget=forms.PasswordInput)
    confirm = forms.CharField(widget=forms.PasswordInput)
    terms = forms.BooleanField(error_messages={'required': 'Please accept the terms to continue.'})

    def clean_email(self):
        e = self.cleaned_data['email'].lower()
        if U.objects.filter(email__iexact=e).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return e

    def clean_phone(self):
        p = self.cleaned_data.get('phone', '')
        if not p:
            return ''
        n = normalise_phone(p)
        if not n:
            raise forms.ValidationError('Enter a valid Kenyan phone number.')
        if U.objects.filter(phone=n).exists():
            raise forms.ValidationError('This phone number is already registered.')
        return n

    def clean(self):
        d = super().clean()
        if d.get('password'):
            validate_password(d['password'])
            if d['password'] != d.get('confirm'):
                self.add_error('confirm', 'Passwords do not match.')
        return d


class ProfileForm(forms.ModelForm):
    class Meta:
        model = U
        fields = ['name', 'phone', 'area', 'lat', 'lon', 'sms_alerts', 'whatsapp_alerts']
        widgets = {
            'lat': forms.HiddenInput(),
            'lon': forms.HiddenInput(),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'area': forms.Select(attrs={'class': 'form-select'}, choices=[(a, a) for a in AREAS]),
        }

    def clean(self):
        d = super().clean()
        if not _in_kenya(d.get('lat'), d.get('lon')):
            self.add_error(None, 'Location must be inside Kenya.')
        return d

    def clean_phone(self):
        p = self.cleaned_data.get('phone', '')
        if not p:
            return ''
        n = normalise_phone(p)
        if not n:
            raise forms.ValidationError('Enter a valid Kenyan phone number.')
        if U.objects.filter(phone=n).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Phone already in use.')
        return n


def _in_kenya(la, lo):
    return la is None or lo is None or (-5 <= la <= 6 and 33 <= lo <= 43)
