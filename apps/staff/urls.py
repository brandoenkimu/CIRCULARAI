from django.urls import path
from . import views

urlpatterns = [
    path('staff/', views.portal, name='staff-portal'),
    path('staff/clock/', views.clock, name='staff-clock'),
    path('staff/payslips/', views.my_payslips, name='staff-payslips'),
    path('staff/payslips/<int:pk>/', views.payslip_view, name='staff-payslip'),
    path('hr/staff/', views.hr_staff, name='hr-staff'),
    path('hr/staff/<int:pk>/', views.hr_staff_edit, name='hr-staff-edit'),
    path('hr/attendance/', views.hr_attendance, name='hr-attendance'),
    path('hr/payroll/', views.hr_payroll, name='hr-payroll'),
    path('hr/payroll/<int:pk>/', views.hr_payslip_edit, name='hr-payslip'),
    path('hr/jobs/', views.hr_jobs, name='hr-jobs'),
    path('hr/applications/', views.hr_applications, name='hr-applications'),
    path('hr/applications/<int:pk>/', views.hr_application, name='hr-application'),
    path('hr/applications/<int:pk>/cv/', views.hr_cv, name='hr-cv'),
    path('careers/status/<str:token>/', views.application_track, name='application-track'),
    path('careers/', views.careers, name='careers'),
    path('careers/<int:pk>/', views.job_detail, name='job-detail'),
]
