from django.contrib import admin
from .models import Application, Attendance, JobPosting, Payslip, StaffProfile

for model in (StaffProfile, Attendance, Payslip, JobPosting, Application):
    admin.site.register(model)
