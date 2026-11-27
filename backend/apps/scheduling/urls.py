from django.urls import path

from . import views

urlpatterns = [
    path("rules/", views.RuleListView.as_view()),
    path("rules/<uuid:rule_id>/", views.RuleDetailView.as_view()),
    path("exceptions/", views.ExceptionListView.as_view()),
    path("exceptions/<uuid:exception_id>/", views.ExceptionDetailView.as_view()),
]
