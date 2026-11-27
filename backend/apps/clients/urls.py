from django.urls import path

from . import views

client_urlpatterns = [
    path("profile/", views.ClientProfileView.as_view()),
    path("language-alerts/", views.LanguageAlertListView.as_view()),
    path("language-alerts/<uuid:alert_id>/", views.LanguageAlertDetailView.as_view()),
]

directory_urlpatterns = [
    path("search/", views.DoctorSearchView.as_view()),
    path("<uuid:doctor_id>/", views.PublicDoctorDetailView.as_view()),
    path("<uuid:doctor_id>/slots/", views.DoctorSlotsView.as_view()),
    path("<uuid:doctor_id>/photo/", views.DoctorPhotoView.as_view()),
]
