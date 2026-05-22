from django.urls import re_path

from .consumers import TrialAudioConsumer

websocket_urlpatterns = [
    re_path(r"ws/trial-audio/$", TrialAudioConsumer.as_asgi()),
]
