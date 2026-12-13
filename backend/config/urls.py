from django.urls import include, path

from apps.accounts import admin_views as account_admin
from apps.audit.views import AuditLogView
from apps.bookings import urls as booking_urls
from apps.calendar_sync.urls import doctor_urlpatterns as calendar_doctor_urlpatterns
from apps.catalog import admin_views as catalog_admin
from apps.clients.urls import client_urlpatterns, directory_urlpatterns
from apps.clinical.urls import client_urlpatterns as clinical_client_urlpatterns
from apps.clinical.urls import doctor_urlpatterns as clinical_doctor_urlpatterns
from apps.clinical.urls import shared_urlpatterns as prescription_urlpatterns
from apps.doctors.urls import admin_urlpatterns as doctor_admin_urlpatterns
from apps.doctors.urls import doctor_urlpatterns
from apps.payouts import urls as payout_urls
from apps.privacy import urls as privacy_urls
from apps.reviews import urls as review_urls

admin_urlpatterns = [
    *doctor_admin_urlpatterns,
    *booking_urls.admin_urlpatterns,
    *review_urls.admin_urlpatterns,
    *privacy_urls.admin_urlpatterns,
    *payout_urls.admin_urlpatterns,
    path("settings/", catalog_admin.PlatformSettingsView.as_view()),
    path("cancellation-rules/", catalog_admin.CancellationRuleView.as_view()),
    path("languages/", catalog_admin.LanguageListView.as_view()),
    path("languages/<slug:key>/", catalog_admin.LanguageDetailView.as_view()),
    path("specialties/", catalog_admin.SpecialtyListView.as_view()),
    path("specialties/<slug:key>/", catalog_admin.SpecialtyDetailView.as_view()),
    path("blocked-medicines/", catalog_admin.BlockedMedicineListView.as_view()),
    path("blocked-medicines/<int:key>/", catalog_admin.BlockedMedicineDetailView.as_view()),
    path("clients/search/", account_admin.ClientSearchView.as_view()),
    path("clients/<uuid:user_id>/", account_admin.ClientDetailView.as_view()),
    path("audit-log/", AuditLogView.as_view()),
]

# Note: no django.contrib.admin. The admin dashboard is the Next.js app over
# these role-checked endpoints.
urlpatterns = [
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/catalog/", include("apps.catalog.urls")),
    path("api/v1/doctor/", include(doctor_urlpatterns)),
    path("api/v1/doctor/", include(booking_urls.doctor_urlpatterns)),
    path("api/v1/doctor/", include(clinical_doctor_urlpatterns)),
    path("api/v1/client/", include(clinical_client_urlpatterns)),
    path("api/v1/prescriptions/", include(prescription_urlpatterns)),
    path("api/v1/doctor/", include(calendar_doctor_urlpatterns)),
    path("api/v1/doctor/", include(review_urls.doctor_urlpatterns)),
    path("api/v1/doctor/", include(payout_urls.doctor_urlpatterns)),
    path("api/v1/sessions/", include("apps.consultations.urls")),
    path("api/v1/doctor/availability/", include("apps.scheduling.urls")),
    path("api/v1/client/", include(client_urlpatterns)),
    path("api/v1/client/", include(booking_urls.client_urlpatterns)),
    path("api/v1/client/", include(review_urls.client_urlpatterns)),
    path("api/v1/me/", include(privacy_urls.me_urlpatterns)),
    path("api/v1/payments/", include("apps.payments.urls")),
    path("api/v1/doctors/", include(directory_urlpatterns)),
    path("api/v1/doctors/", include(review_urls.directory_urlpatterns)),
    path("api/v1/admin/", include(admin_urlpatterns)),
]
