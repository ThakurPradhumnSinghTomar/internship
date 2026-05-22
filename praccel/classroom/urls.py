from django.urls import path, include
from django.views.generic import TemplateView
from rest_framework.routers import DefaultRouter

from . import textbook_view, views
from praccel.classroom.api.v2.views import DrawingAnimationViewSet

app_name = "classrooms"

# Router for ViewSets
router = DefaultRouter()
router.register(r"drawing/animations", DrawingAnimationViewSet, basename="drawing-animation")

urlpatterns = router.urls + [
    path("get-students", views.get_students, name="get-students"),
    path("get-sessions/", views.get_sessions, name="get-sessions"),
    path(
        "get-textbook-chapters",
        views.get_textbook_chapters,
        name="get-textbook-chapters",
    ),
    path("create-session", views.create_session, name="create-session"),
    path("update-session-reading-standard", views.update_session_reading_standard, name="update-session-reading-standard"),
    path("get-story", views.get_story, name="get-story"),
    path(
        "get-classroom-submission",
        views.get_student_classroom_submissions,
        name="get-classroom-submission",
    ),
    path(
        "get-classroom-chapters/",
        textbook_view.get_textbook_classroom,
        name="get_textbook_classroom",
    ),
    path(
        "submissions/summary/",
        views.TeacherSubmissionSummaryAPIView.as_view(),
        name="teacher-submission-summary",
    ),
    path("wallet/", views.classroom_credit_summary),
    path("videos/", views.classroom_video_list, name="classroom-video-list"),
    # Drawing Activity Endpoints
    path("drawing/submit", views.submit_drawing, name="drawing-submit"),
    # Game Session Endpoints
    path("game/submit", views.submit_game, name="game-submit"),
]
