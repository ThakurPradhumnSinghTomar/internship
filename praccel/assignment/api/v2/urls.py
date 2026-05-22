from django.urls import path

from praccel.assignment.api.v2 import views

urlpatterns = [
    path("", views.get_assignments_list_for_teacher),
    path(
        "passages/assign-student/",
        views.assign_passage_to_student,
        name="assign_passage_to_student",
    ),
    path("student/recordings/", views.StudentAssignmentRecordingsAPIView.as_view()),
    path("submissions/cancel/", views.CancelLastSubmissionAPIView.as_view()),
    # Quiz & Coloring Submissions
    path(
        "<int:assignment_id>/quiz-submission/",
        views.QuizSubmissionAPIView.as_view(),
        name="quiz_submission",
    ),
    path(
        "<int:assignment_id>/coloring-submission/",
        views.ColoringSubmissionAPIView.as_view(),
        name="coloring_submission",
    ),
]
