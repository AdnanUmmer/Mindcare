from django.urls import path

from . import views

doctor_urlpatterns = [
    path("payouts/", views.DoctorPayoutListView.as_view()),
    path("payouts/<uuid:payout_id>/", views.DoctorPayoutDetailView.as_view()),
]
admin_urlpatterns = [
    path("payouts/", views.AdminPayoutListView.as_view()),
    path("payouts/export.csv", views.AdminPayoutCsvView.as_view()),
    path("reports/summary/", views.AdminSummaryView.as_view()),
]
