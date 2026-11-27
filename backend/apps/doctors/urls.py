from django.urls import path

from . import views

doctor_urlpatterns = [
    path("profile/", views.DoctorProfileView.as_view()),
    path("profile/submit/", views.DoctorSubmitView.as_view()),
    path("documents/", views.DoctorDocumentListView.as_view()),
    path("documents/<uuid:doc_id>/", views.DoctorDocumentDetailView.as_view()),
]

admin_urlpatterns = [
    path("doctors/", views.AdminDoctorListView.as_view()),
    path("doctors/<uuid:doctor_id>/", views.AdminDoctorDetailView.as_view()),
    path(
        "doctors/<uuid:doctor_id>/documents/<uuid:doc_id>/file/",
        views.AdminDocumentFileView.as_view(),
    ),
    path("doctors/<uuid:doctor_id>/practice/", views.AdminDoctorPracticeView.as_view()),
    path("doctors/<uuid:doctor_id>/<slug:action>/", views.AdminDoctorActionView.as_view()),
]
