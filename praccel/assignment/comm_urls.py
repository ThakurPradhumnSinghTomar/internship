from django.urls import path
from . import community_views

urlpatterns = [
    path(
        "reading-questions/",
        community_views.ReadingQuestionListAPIView.as_view(),
        name="reading-question-list",
    ),
    path(
        "reading-questions/create/",
        community_views.ReadingQuestionCreateAPIView.as_view(),
        name="reading-question-create",
    ),
    path(
        "reading-questions/<int:question_id>/feedback/",
        community_views.reading_question_feedback,
        name="reading-question-feedback",
    ),
]
