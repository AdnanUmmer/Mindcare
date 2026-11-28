from django.urls import path

from . import views

me_urlpatterns = [
    path("data-requests/", views.MyDataRequestsView.as_view()),
    path("data-requests/<uuid:request_id>/export/", views.MyExportView.as_view()),
]

admin_urlpatterns = [
    path("data-requests/", views.AdminDataRequestListView.as_view()),
    path("data-requests/<uuid:request_id>/complete/", views.AdminCompleteView.as_view()),
    path("data-requests/<uuid:request_id>/reject/", views.AdminRejectView.as_view()),
    path("data-requests/<uuid:request_id>/correct/", views.AdminCorrectView.as_view()),
]
