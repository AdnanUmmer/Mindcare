from django.urls import path

from . import views

urlpatterns = [
    path("razorpay/webhook/", views.RazorpayWebhookView.as_view()),
]
