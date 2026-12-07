from django.urls import path
from . import views, oauth, recovery, privacy

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('login/code/', views.otp_view, name='otp'),
    path('login/code/resend/', views.otp_resend, name='otp-resend'),
    path('signup/', views.signup_view, name='signup'),
    path('logout/', views.logout_view, name='logout'),
    path('forgot/', recovery.forgot, name='forgot'),
    path('reset/<uidb64>/<token>/', recovery.reset, name='reset'),
    path('verify/<str:token>/', recovery.verify, name='verify'),
    path('verify-resend/', recovery.resend, name='verify-resend'),
    path('profile/', views.profile_view, name='profile'),
    path('account/data/', privacy.export_data, name='export-data'),
    path('account/delete/', privacy.delete_account, name='delete-account'),
    path('auth/app/<str:provider>/', oauth.app_start, name='oauth-app-start'),
    path('auth/<str:provider>/', oauth.start, name='oauth-start'),
    path('auth/<str:provider>/callback/', oauth.callback, name='oauth-callback'),
    path('welcome/', oauth.onboard, name='onboard'),
]
