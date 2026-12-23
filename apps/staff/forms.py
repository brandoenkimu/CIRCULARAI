from decimal import Decimal
from django import forms
from django.contrib.auth import get_user_model
from apps.accounts.models import STAFF_ROLES, ROLES, normalise_phone
from .models import Application, JobPosting, Payslip, StaffProfile

U = get_user_model()


class BootstrapMixin:
    """Gives every field the Bootstrap look so templates can simply print the field."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            kind = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            field.widget.attrs.setdefault('class', kind)


HIREABLE = [r for r in ROLES if r[0] in STAFF_ROLES and r[0] != 'admin']


class StaffCreateForm(BootstrapMixin, forms.Form):
    name = forms.CharField(max_length=80)
    email = forms.EmailField()
    role = forms.ChoiceField(choices=HIREABLE)
    job_title = forms.CharField(max_length=80, required=False)
    monthly_salary = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2, initial=0)

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if U.objects.filter(email=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email


class StaffProfileForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = StaffProfile
        fields = [
            'job_title',
            'department',
            'employment_type',
            'monthly_salary',
            'pay_phone',
            'hire_date',
            'status',
        ]
        widgets = {'hire_date': forms.DateInput(attrs={'type': 'date'})}

    def clean_pay_phone(self):
        raw = self.cleaned_data['pay_phone']
        if raw and not normalise_phone(raw):
            raise forms.ValidationError('Use a Kenyan number such as 0712345678.')
        return normalise_phone(raw)


class PayslipForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Payslip
        fields = [
            'basic',
            'allowances',
            'paye',
            'nssf',
            'shif',
            'housing_levy',
            'other_deductions',
            'notes',
        ]

    def clean(self):
        data = super().clean()
        for name, value in list(data.items()):
            if isinstance(value, Decimal) and value < 0:
                self.add_error(name, 'Cannot be negative.')
        return data


class JobForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = JobPosting
        fields = [
            'title',
            'role',
            'department',
            'employment_type',
            'location',
            'description',
            'requirements',
            'deadline',
        ]
        widgets = {
            'deadline': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 5}),
            'requirements': forms.Textarea(attrs={'rows': 4}),
            'role': forms.Select(choices=HIREABLE),
        }


class ApplicationForm(BootstrapMixin, forms.ModelForm):
    website = forms.CharField(required=False)  # honeypot: real people leave it empty
    cv_file = forms.FileField(
        required=False,
        label='Your CV (PDF or Word, up to 5 MB)',
        widget=forms.ClearableFileInput(attrs={'accept': '.pdf,.docx,.txt', 'class': 'form-control'}),
    )

    class Meta:
        model = Application
        fields = ['name', 'email', 'phone', 'education', 'years_experience', 'skills', 'portfolio', 'cv_file', 'cv_link', 'cover_letter']
        widgets = {
            'cover_letter': forms.Textarea(attrs={'rows': 6}),
            'years_experience': forms.NumberInput(attrs={'min': 0, 'max': 50}),
            'skills': forms.TextInput(attrs={'placeholder': 'e.g. Python, Django, customer support'}),
        }
        labels = {'cv_link': 'Or a link to your CV (optional)', 'portfolio': 'Portfolio, GitHub or LinkedIn (optional)'}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields['years_experience'].required = False
        self.fields['education'].required = False

    def clean_years_experience(self):
        return self.cleaned_data.get('years_experience') or 0

    def clean_cv_file(self):
        from .cvcheck import ALLOWED, MAX_BYTES

        f = self.cleaned_data.get('cv_file')
        if f:
            ext = '.' + f.name.lower().rpartition('.')[2]
            if ext not in ALLOWED:
                raise forms.ValidationError('Upload a PDF, Word (.docx) or text file.')
            if f.size > MAX_BYTES:
                raise forms.ValidationError('The file is larger than 5 MB.')
        return f

    def clean(self):
        d = super().clean()
        if not d.get('cv_file') and not d.get('cv_link'):
            self.add_error('cv_file', 'Upload your CV, or give a link to it.')
        return d

    def clean_website(self):
        if self.cleaned_data['website']:
            raise forms.ValidationError('Spam detected.')

    def clean_cv_link(self):
        link = self.cleaned_data['cv_link']
        if link and not link.startswith(('https://', 'http://')):
            raise forms.ValidationError('Use a web link starting with https://')
        return link

    def validate_unique(self):
        pass  # the view reports "already applied" in plain words
