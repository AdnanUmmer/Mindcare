from django.urls import path

from . import views

urlpatterns = [
    path("<uuid:booking_id>/", views.SessionDetailView.as_view()),
    path("<uuid:booking_id>/join/", views.SessionJoinView.as_view()),
    path("<uuid:booking_id>/messages/", views.SessionMessagesView.as_view()),
]
