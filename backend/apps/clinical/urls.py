from django.urls import path

from . import views

doctor_urlpatterns = [
    path("bookings/<uuid:booking_id>/notes/", views.BookingNotesView.as_view()),
    path("notes/<uuid:note_id>/amend/", views.NoteAmendView.as_view()),
    path("bookings/<uuid:booking_id>/prescriptions/", views.DoctorPrescriptionsView.as_view()),
]

client_urlpatterns = [
    path("bookings/<uuid:booking_id>/prescriptions/", views.ClientPrescriptionsView.as_view()),
]

shared_urlpatterns = [
    path("<uuid:prescription_id>/pdf/", views.PrescriptionPdfView.as_view()),
]
