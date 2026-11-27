from django.urls import path

from . import views

urlpatterns = [
    path("csrf/", views.CsrfView.as_view()),
    path("register/client/", views.ClientRegisterView.as_view()),
    path("register/doctor/", views.DoctorRegisterView.as_view()),
    path("login/", views.LoginView.as_view()),
    path("logout/", views.LogoutView.as_view()),
    path("me/", views.MeView.as_view()),
    path("mfa/totp/setup/", views.TotpSetupView.as_view()),
    path("mfa/totp/confirm/", views.TotpConfirmView.as_view()),
    path("mfa/verify/", views.MfaVerifyView.as_view()),
]
