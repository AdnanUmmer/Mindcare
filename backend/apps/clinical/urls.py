from django.urls import path

from . import views

doctor_urlpatterns = [
    path("bookings/<uuid:booking_id>/notes/", views.BookingNotesView.as_view()),
    path("notes/<uuid:note_id>/amend/", views.NoteAmendView.as_view()),
]
