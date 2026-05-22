# urls.py
from django.urls import path
from .views import HelpfulFeedbackAPIView

urlpatterns = [
    path("helpful-feedback/", HelpfulFeedbackAPIView.as_view()),
]

