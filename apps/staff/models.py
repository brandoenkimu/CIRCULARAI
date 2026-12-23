"""Staff records: employment profile, daily attendance, monthly payslips, job postings and applications."""

from datetime import time
from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone


class StaffProfile(models.Model):
    TYPES = [('full', 'Full time'), ('part', 'Part time'), ('contract', 'Contract')]
    STATUS = [('active', 'Active'), ('suspended', 'Suspended'), ('exited', 'Exited')]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='staff_profile'
    )
    employee_no = models.CharField(max_length=12, unique=True, blank=True)
    job_title = models.CharField(max_length=80, blank=True)
    department = models.CharField(max_length=60, blank=True)
    employment_type = models.CharField(max_length=10, choices=TYPES, default='full')
    monthly_salary = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0'))
    pay_phone = models.CharField(
        max_length=13, blank=True, help_text='M-Pesa number the salary is sent to'
    )
    hire_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=10, choices=STATUS, default='active')

    class Meta:
        ordering = ['employee_no']

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.employee_no:
            self.employee_no = f'CA-{self.pk:04d}'
            super().save(update_fields=['employee_no'])

    def __str__(self):
        return f'{self.employee_no} {self.user.name}'


class Attendance(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='attendance'
    )
    day = models.DateField(default=timezone.localdate, db_index=True)
    clock_in = models.DateTimeField(default=timezone.now)
    clock_out = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('user', 'day')
        ordering = ['-day']

    @property
    def hours(self):
        end = self.clock_out or timezone.now()
        return round((end - self.clock_in).total_seconds() / 3600, 2)

    @property
    def late(self):
        start = time.fromisoformat(getattr(settings, 'STAFF_WORKDAY_START', '09:00'))
        return timezone.localtime(self.clock_in).time() > start


class Payslip(models.Model):
    STATUS = [('draft', 'Draft'), ('approved', 'Approved'), ('paid', 'Paid')]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='payslips'
    )
    period = models.DateField(help_text='First day of the pay month')
    basic = models.DecimalField(max_digits=10, decimal_places=2)
    allowances = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0'))
    paye = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0'))
    nssf = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0'))
    shif = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0'))
    housing_levy = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0'))
    other_deductions = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0'))
    notes = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default='draft')
    reference = models.CharField(max_length=40, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+'
    )

    class Meta:
        unique_together = ('user', 'period')
        ordering = ['-period', 'user__name']

    @property
    def gross(self):
        return self.basic + self.allowances

    @property
    def deductions(self):
        return self.paye + self.nssf + self.shif + self.housing_levy + self.other_deductions

    @property
    def net(self):
        return self.gross - self.deductions


class JobPosting(models.Model):
    STATUS = [('open', 'Open'), ('closed', 'Closed')]

    title = models.CharField(max_length=100)
    role = models.CharField(
        max_length=12,
        default='support',
        help_text='Account type the person gets if hired (support, developer, maintenance, analyst, hr)',
    )
    department = models.CharField(max_length=60, blank=True)
    employment_type = models.CharField(max_length=10, choices=StaffProfile.TYPES, default='full')
    location = models.CharField(max_length=80, default='Kerugoya / remote')
    description = models.TextField()
    requirements = models.TextField(blank=True)
    deadline = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=8, choices=STATUS, default='open')
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']

    @property
    def accepting(self):
        return self.status == 'open' and (
            not self.deadline or self.deadline >= timezone.localdate()
        )


def _token():
    import uuid

    return uuid.uuid4().hex


class Application(models.Model):
    STATUS = [
        ('new', 'New'),
        ('shortlisted', 'Shortlisted'),
        ('interview', 'Interview'),
        ('offered', 'Offered'),
        ('hired', 'Hired'),
        ('rejected', 'Rejected'),
    ]

    job = models.ForeignKey(JobPosting, on_delete=models.CASCADE, related_name='applications')
    name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    cv_link = models.URLField(blank=True, help_text='Link to your CV (Drive, LinkedIn, GitHub)')
    cover_letter = models.TextField(max_length=3000)
    status = models.CharField(max_length=12, choices=STATUS, default='new')
    notes = models.CharField(max_length=300, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    # --- onboarding and CV check
    EDUCATION = [
        ('', 'Select'),
        ('secondary', 'Secondary school'),
        ('certificate', 'Certificate'),
        ('diploma', 'Diploma'),
        ('degree', "Bachelor's degree"),
        ('masters', "Master's degree or higher"),
    ]
    AI = [('pending', 'Not checked'), ('valid', 'Valid CV'), ('review', 'Needs a human look'), ('invalid', 'Not a valid CV')]
    cv_file = models.FileField(upload_to='cvs/', blank=True)
    education = models.CharField(max_length=12, choices=EDUCATION, blank=True)
    years_experience = models.PositiveSmallIntegerField(default=0)
    skills = models.CharField(max_length=300, blank=True)
    portfolio = models.URLField(blank=True)
    token = models.CharField(max_length=32, db_index=True, default=_token)
    ai_verdict = models.CharField(max_length=8, choices=AI, default='pending')
    ai_score = models.PositiveSmallIntegerField(null=True, blank=True)
    ai_report = models.JSONField(default=dict, blank=True)
    cv_hash = models.CharField(max_length=64, blank=True, db_index=True)
    interview_at = models.DateTimeField(null=True, blank=True)
    interview_where = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ['-created']
        unique_together = ('job', 'email')
