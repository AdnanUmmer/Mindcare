from django.urls import path

from . import views

client_urlpatterns = [
    path("bookings/", views.ClientBookingListView.as_view()),
    path("bookings/<uuid:booking_id>/", views.ClientBookingDetailView.as_view()),
    path("bookings/<uuid:booking_id>/pay/", views.ClientPayView.as_view()),
    path("bookings/<uuid:booking_id>/cancel-quote/", views.ClientCancelQuoteView.as_view()),
    path("bookings/<uuid:booking_id>/cancel/", views.ClientCancelView.as_view()),
]

doctor_urlpatterns = [
    path("bookings/", views.DoctorBookingListView.as_view()),
    path("bookings/<uuid:booking_id>/cancel/", views.DoctorCancelView.as_view()),
    path("bookings/<uuid:booking_id>/complete/", views.DoctorCompleteView.as_view()),
    path("bookings/<uuid:booking_id>/no-show/", views.DoctorNoShowView.as_view()),
]

admin_urlpatterns = [
    path("bookings/", views.AdminBookingListView.as_view()),
    path("bookings/<uuid:booking_id>/", views.AdminBookingDetailView.as_view()),
    path("bookings/<uuid:booking_id>/fee-override/", views.AdminFeeOverrideView.as_view()),
    path("bookings/<uuid:booking_id>/outcome/", views.AdminOutcomeView.as_view()),
]
