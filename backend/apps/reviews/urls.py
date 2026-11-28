from django.urls import path

from . import views

client_urlpatterns = [
    path("bookings/<uuid:booking_id>/review/", views.ClientReviewView.as_view()),
]
directory_urlpatterns = [
    path("<uuid:doctor_id>/reviews/", views.PublicDoctorReviewsView.as_view()),
]
doctor_urlpatterns = [
    path("reviews/", views.DoctorOwnReviewsView.as_view()),
]
admin_urlpatterns = [
    path("reviews/", views.AdminReviewListView.as_view()),
    path("reviews/<uuid:booking_id>/hide/", views.AdminHideReviewView.as_view()),
    path("reviews/<uuid:booking_id>/unhide/", views.AdminUnhideReviewView.as_view()),
]
