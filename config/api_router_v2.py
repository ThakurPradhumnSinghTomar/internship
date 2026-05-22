# config/api_router_v2.py

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from praccel.users.api.v2.views import TeacherViewStudentViewSet

router_v2 = DefaultRouter()
router_v2.register("view-student", TeacherViewStudentViewSet, basename="view_student")

urlpatterns = [
    path("", include(router_v2.urls)),
    path("assignments/", include("praccel.assignment.api.v2.urls")),
    path("textbooks/", include("praccel.classroom.api.v2.urls")),
]
