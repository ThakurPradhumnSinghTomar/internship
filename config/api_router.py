from django.conf import settings
from django.urls import include, path
from rest_framework.routers import DefaultRouter, SimpleRouter

from praccel.assignment.api.views import (
    AssignmentViewSet,
    ReadingContentTranslationsView,
    RetrieveQuizView,
    SubmitQuizResponsesView,
    SubmittedRecordingsViewSet,
    student_assignment_summary,
    teacher_submission_summary,
)
from praccel.core.api.views import ContactUsView, FAQViewSet
from praccel.users.api.views import (
    PreloadedProfileImageViewSet,
    StudentViewSet,
    SubscriptionViewSet,
    TeacherCreditWalletListAPIView,
    TeacherViewSet,
    UserPreferencesViewSet,
    UserSubscriptionViewSet,
    UserViewSet,
    UserListView,
)

# from praccel.users.admin import bulk_pause_view

if settings.DEBUG:
    router = DefaultRouter()
else:
    router = SimpleRouter()

router.register("users", UserViewSet)
router.register("students", StudentViewSet)
router.register("teachers", TeacherViewSet)
router.register("assignments", AssignmentViewSet)
router.register("submit-recordings", SubmittedRecordingsViewSet)
router.register("faqs", FAQViewSet)
router.register("subscriptions", SubscriptionViewSet)
router.register("user-subscriptions", UserSubscriptionViewSet)
router.register("user-preferences", UserPreferencesViewSet, basename="user-preferences")
router.register("preloaded-profile-images", PreloadedProfileImageViewSet)

app_name = "api"
urlpatterns = router.urls + [
    path("all-users/", UserListView.as_view()),
    path("teacher/wallet/", TeacherCreditWalletListAPIView.as_view()),
    path("school/", include("praccel.school.api.urls")),
    path("core/contact-us/", ContactUsView.as_view(), name="contact_us"),
    path("classroom/", include("praccel.classroom.urls"), name="classroom"),
    path("notifications/", include("praccel.notification.urls"), name="notifications"),
    path("nested_admin/", include("nested_admin.urls")),
    path("trail/", include("praccel.trial.urls")),
    path(
        "quiz/<int:assignment_id>/",
        SubmitQuizResponsesView.as_view(),
        name="submit_quiz_responses",
    ),  # Correct path for quiz view
    path(
        "get_quiz/<int:reading_content_id>/",
        RetrieveQuizView.as_view(),
        name="get_quiz_responses",
    ),
    path(
        "reading-content/<int:reading_content_id>/translations/",
        ReadingContentTranslationsView.as_view(),
        name="reading_content_translations",
    ),
    path("teacher-summary/", teacher_submission_summary, name="teacher-summary"),
    path(
        "student-summary/",
        student_assignment_summary,
        name="student_assignment_summary",
    ),
    path("track/", include("praccel.student_tracking.urls")),
    path("core/", include("praccel.core.api.urls")),
    path("feedback/", include("praccel.feedbacks.urls")),

]
