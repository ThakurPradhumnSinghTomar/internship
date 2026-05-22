# praccel/school/api/urls.py
from django.urls import path
from .views import (
    SchoolBranchListView,
    QuestionListView,
    QuestionDetailView,
    ColoringQuestionListView,
    ColoringQuestionDetailView,
)

urlpatterns = [
    # School branches endpoint
    path("branches/", SchoolBranchListView.as_view(), name="branch-list"),
    
    # Questions endpoints
    path("questions/", QuestionListView.as_view(), name="question-list"),
    path("questions/<int:pk>/", QuestionDetailView.as_view(), name="question-detail"),
    
    # Coloring Testing endpoints
    path("coloring/", ColoringQuestionListView.as_view(), name="coloring-list"),
    path("coloring/<int:pk>/", ColoringQuestionDetailView.as_view(), name="coloring-detail"),
]

