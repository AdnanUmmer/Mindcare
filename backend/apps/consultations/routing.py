from django.urls import path

from .consumers import SessionChatConsumer

# Under /api/ so the Next.js proxy forwards it like the rest of the API (same origin,
# same session cookie).
websocket_urlpatterns = [
    path("api/v1/ws/sessions/<uuid:booking_id>/", SessionChatConsumer.as_asgi()),
]
