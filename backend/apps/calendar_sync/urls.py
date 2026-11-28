from django.urls import path

from . import views

doctor_urlpatterns = [
    path("calendar/", views.CalendarStatusView.as_view()),
    path("calendar/connect/", views.CalendarConnectView.as_view()),
    path("calendar/callback/", views.CalendarCallbackView.as_view()),
    path("calendar/disconnect/", views.CalendarDisconnectView.as_view()),
]
