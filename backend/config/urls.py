from django.urls import include, path

from apps.doctors.urls import admin_urlpatterns, doctor_urlpatterns

# Note: no django.contrib.admin. The admin dashboard is the Next.js app over
# these role-checked endpoints.
urlpatterns = [
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/catalog/", include("apps.catalog.urls")),
    path("api/v1/doctor/", include(doctor_urlpatterns)),
    path("api/v1/admin/", include(admin_urlpatterns)),
]
