from datetime import datetime

from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Avg, OuterRef, Q, Subquery
from django.db.models.functions import Concat
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.generic import DetailView, RedirectView, UpdateView
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from praccel.classroom.models import SessionStudentSubmissionMap
from praccel.school.api.serializers import SectionSerializer
from praccel.school.models import Section
from praccel.users.models import Student, Teacher, YouTubeLink

User = get_user_model()


class UserDetailView(LoginRequiredMixin, DetailView):

    model = User
    slug_field = "username"
    slug_url_kwarg = "username"


user_detail_view = UserDetailView.as_view()


class UserUpdateView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):

    model = User
    fields = ["name"]
    success_message = _("Information successfully updated")

    def get_success_url(self):
        assert (
            self.request.user.is_authenticated
        )  # for mypy to know that the user is authenticated
        return self.request.user.get_absolute_url()

    def get_object(self):
        return self.request.user


user_update_view = UserUpdateView.as_view()


class UserRedirectView(LoginRequiredMixin, RedirectView):

    permanent = False

    def get_redirect_url(self):
        return reverse("users:detail", kwargs={"username": self.request.user.username})


user_redirect_view = UserRedirectView.as_view()


@api_view(["GET"])
@permission_classes([AllowAny])
def fetch_youtube_links(request):
    """
    Fetch all YouTube links ordered by sequence number.
    """
    links = YouTubeLink.objects.order_by("seq_no")

    data = [
        {
            "seq_no": link.seq_no,
            "url": link.url,
        }
        for link in links
    ]

    return Response({"youtube_links": data}, status=200)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_teacher_students(request):
    try:
        teacher = Teacher.objects.get(user_id=request.user.id)
    except Teacher.DoesNotExist:
        return Response(
            {"error": "Teacher not found."}, status=status.HTTP_404_NOT_FOUND
        )

    # Parse dates from query params
    start_date_str = request.GET.get("start_date")
    end_date_str = request.GET.get("end_date")

    try:
        start_date = (
            datetime.strptime(start_date_str, "%Y-%m-%d") if start_date_str else None
        )
        end_date = datetime.strptime(end_date_str, "%Y-%m-%d") if end_date_str else None
        if start_date and end_date and start_date > end_date:
            return Response(
                {"error": "start_date cannot be after end_date."},
                status=status.HTTP_400_BAD_REQUEST,
            )
    except ValueError:
        return Response(
            {"error": "Invalid date format. Use YYYY-MM-DD."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Filters for scores
    score_filters = Q(session__teacher=teacher)
    if start_date:
        score_filters &= Q(submitted_at__date__gte=start_date)
    if end_date:
        score_filters &= Q(submitted_at__date__lte=end_date)

    # Subquery for average score per student
    avg_score_subquery = (
        SessionStudentSubmissionMap.objects.filter(
            score_filters, student=OuterRef("pk")
        )
        .values("student")
        .annotate(avg_score=Avg("score"))
        .values("avg_score")
    )

    # Get students
    students = (
        Student.objects.filter(
            school__name=teacher.school.name,
            section__teachers__user_id=teacher.user.id,
            id__in=SessionStudentSubmissionMap.objects.filter(
                score_filters
            ).values_list("student_id", flat=True),
        )
        .distinct()
        .annotate(classroom_avg_score=Subquery(avg_score_subquery))
    )

    # Get sections with related students
    sections = (
        Section.objects.filter(
            teachers__user_id=teacher.user.id, school_branch=teacher.school_branch
        )
        .select_related("standard")
        .prefetch_related("section_students")
        .annotate(standard_section=Concat("standard__name", "name"))
    )

    # Serialize data
    serializer = SectionSerializer(
        sections, many=True, context={"students_with_scores": students}
    )

    return Response(serializer.data, status=status.HTTP_200_OK)
