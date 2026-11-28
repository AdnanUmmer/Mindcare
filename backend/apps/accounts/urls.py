from django.urls import path

from . import account_views, views

urlpatterns = [
    path("password/forgot/", account_views.ForgotPasswordView.as_view()),
    path("password/reset/", account_views.ResetPasswordView.as_view()),
    path("password/change/", account_views.ChangePasswordView.as_view()),
    path("email/verify/send/", account_views.SendEmailVerificationView.as_view()),
    path("email/verify/", account_views.VerifyEmailView.as_view()),
    path("account/", account_views.AccountView.as_view()),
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
