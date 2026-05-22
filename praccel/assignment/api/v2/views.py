import logging

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from praccel.assignment.api.v2.serializers import (
    AssignmentListSerializer,
    StudentRecordingSerializer,
    QuizSubmissionSerializer,
    QuizSubmissionCreateSerializer,
    ColoringSubmissionSerializer,
    ColoringSubmissionCreateSerializer,
)
from praccel.assignment.models import (
    Assignment,
    ReadingContent,
    StudentReadingContentMap,
    SubmittedRecordings,
    QuizSubmission,
    ColoringSubmission,
)
from praccel.core.email_service import EmailService
from praccel.notification.fcm import push_assignment_notification
from praccel.notification.tasks import send_passage_assigned_notification
from praccel.school.models import Section
from praccel.users.models import Student, Teacher

logger = logging.getLogger(__name__)


class StandardResultsSetPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"  # allow ?page_size=20
    max_page_size = 100


@extend_schema(
    tags=["Assignments V2"],
    parameters=[
        OpenApiParameter(
            name="standard",
            description="Filter by class/standard ID",
            required=False,
            type=int,
        ),
        OpenApiParameter(
            name="date",
            description="Filter by given_date (YYYY-MM-DD)",
            required=False,
            type=str,
        ),
        OpenApiParameter(
            name="page", description="Page number", required=False, type=int
        ),
        OpenApiParameter(
            name="page_size",
            description="Number of results per page",
            required=False,
            type=int,
        ),
    ],
    responses=AssignmentListSerializer(many=True),
)
@api_view(["GET"])
def get_assignments_list_for_teacher(request):
    """
    Efficient, paginated list of assignments for the logged-in teacher.
    Supports filtering by 'standard' and 'given_date'.
    """

    user = request.user
    qs = (
        Assignment.objects.select_related("teacher", "standard", "section")
        .prefetch_related("students", "reading_contents")
        .order_by("-given_date")
    )

    # 🧠 Optional: limit to logged-in teacher
    if hasattr(user, "teacher"):
        qs = qs.filter(teacher=user.teacher)
        # 🔍 Apply filters dynamically
        filters = Q()
        if standard := request.GET.get("standard"):
            filters &= Q(standard=standard)
        if given_date := request.GET.get("date"):
            filters &= Q(given_date__date=given_date)

        assignments = qs.filter(filters)

        # 🔢 Pagination
        paginator = StandardResultsSetPagination()
        result_page = paginator.paginate_queryset(assignments, request)

        serializer = AssignmentListSerializer(result_page, many=True)

        return paginator.get_paginated_response(serializer.data)
    else:
        raise PermissionDenied("Only teachers can access this endpoint.")


@extend_schema(
    tags=["Assignments V2"],
)
@api_view(["POST"])
def assign_passage_to_student(request):
    """
    Assigns the next suitable reading passage to an individual student based on their
    reading level (WCPM) and assignment history. This operation is atomic.
    """
    user = request.user
    if not hasattr(user, "teacher"):
        raise PermissionDenied("Only teachers can access this endpoint.")

    teacher = user.teacher
    school_branch = teacher.school_branch.name

    student_username = request.data.get("student_username")
    if not student_username:
        return Response(
            {"detail": "Student username is required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        # Use select_related for efficiency, fetching related objects in a single query
        student = (
            Student.objects.select_related(
                "user", "section", "standard", "reading_standard"
            )
            .filter(user__username=student_username)
            .first()
        )

        if not student:
            return Response(
                {
                    "status": "failure",
                    "detail": f"Student with username '{student_username}' does not exist",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        # --- Permission Check ---
        # A more readable and efficient way to check permission
        if not student.section.teachers.filter(id=teacher.id).exists():
            return Response(
                {
                    "status": "failure",
                    "detail": "You do not have permission to assign content to this student.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # --- Find Suitable Content ---
        # Base queryset for all potentially available content
        available_contents = ReadingContent.objects.filter(
            standard=student.reading_standard,
            type="passage",
            active=True,
            textbook_listening=False,
        )

        # Filter for content that matches the student's current WCPM
        suitable_contents = available_contents.filter(
            wcpm_map__min_wcpm__lte=student.avg_wcpm,
            wcpm_map__max_wcpm__gt=student.avg_wcpm,
        )

        if not suitable_contents.exists():
            error_message = (
                "This user does not have a proper reading class linked to their WCPM."
            )
            EmailService.send_individual_assignment_creation_failed_alert(
                teacher, school_branch, student.user.username, error_message
            )
            return Response(
                {
                    "status": "failure",
                    "detail": "Assignment Failed",
                    "student": student.user.username,
                    "reason": error_message,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # --- Determine the Next Passage to Assign ---
        recent_map = (
            StudentReadingContentMap.objects.filter(
                student=student,
                assignment__academic_year=student.standard.academic_year,
                reading_content__in=suitable_contents,
            )
            .order_by("-assignment__given_date")
            .first()
        )

        next_contents_queryset = suitable_contents.order_by("sequence_number")

        if recent_map:
            # If a recent assignment exists, find the next one in sequence
            last_sequence_num = recent_map.reading_content.sequence_number
            next_contents_queryset = suitable_contents.filter(
                sequence_number__gt=last_sequence_num
            ).order_by("sequence_number")

            # If they finished all passages, loop back to the beginning of the suitable list
            if not next_contents_queryset.exists():
                next_contents_queryset = suitable_contents.order_by("sequence_number")

        # --- Avoid Re-assigning Content (Efficiently) ---
        # 1. Fetch all content IDs this student has EVER been assigned this year.
        assigned_content_ids = set(
            StudentReadingContentMap.objects.filter(
                student=student,
                assignment__academic_year=student.standard.academic_year,
            ).values_list("reading_content_id", flat=True)
        )

        # 2. Find the first content from our ordered list that is NOT in the assigned set.
        content_to_assign = None
        for content in next_contents_queryset:
            if content.id not in assigned_content_ids:
                content_to_assign = content
                break  # Found one, stop searching

        if not content_to_assign:
            error_message = "No new passages are available for this user at their current reading level."
            EmailService.send_individual_assignment_creation_failed_alert(
                teacher, school_branch, student.user.username, error_message
            )

            return Response(
                {
                    "status": "failure",
                    "detail": "Assignment Failed",
                    "student": student.user.username,
                    "reason": error_message,
                }
            )

        # --- Create Database Objects Atomically ---
        # Only create objects now that we are sure everything is valid.
        with transaction.atomic():
            assignment = Assignment.objects.create(
                standard=student.standard,
                section=student.section,
                teacher=teacher,
                type="passage",
                academic_year=student.standard.academic_year,
            )
            assignment.reading_contents.add(content_to_assign)

            StudentReadingContentMap.objects.create(
                student=student,
                assignment=assignment,
                reading_content=content_to_assign,
            )
        # --- Trigger Notification Task (Async via Celery) ---
        # send_passage_assigned_notification.delay(
        #     student.user.id,
        #     f"{teacher.user.first_name} {teacher.user.last_name}",
        #     content_to_assign.title,
        # )
        push_assignment_notification(student, content_to_assign, assignment, "passage")

        return Response(
            {
                "detail": "Assignment created successfully",
                "assignment_id": assignment.id,
                "reading_content_id": content_to_assign.id,  # Fixed the bug here
            },
            status=status.HTTP_201_CREATED,
        )

    except Teacher.DoesNotExist:
        return Response(
            {"detail": "Authenticated user is not associated with a teacher profile."},
            status=status.HTTP_403_FORBIDDEN,
        )
    except Exception as e:
        logger.error(f"Error in assign_passage_individually: {str(e)}")
        return Response(
            {"detail": f"An unexpected error occurred: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


class StudentAssignmentRecordingsAPIView(APIView):
    permission_classes = [IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    def get(self, request):
        student = request.user.student
        assignment_id = request.query_params.get("assignment_id")

        qs = SubmittedRecordings.objects.filter(
            student=student
        ).select_related(
            "assignment",
            "reading_content"
        ).prefetch_related(
            "misspelled_words"
        )

        if assignment_id:
            qs = qs.filter(assignment__id=assignment_id)

        serializer = StudentRecordingSerializer(qs, many=True, context={"student": student})

        return Response({
            "status": "success",
            "message": "",
            "data": serializer.data
        })


class CancelLastSubmissionAPIView(APIView):
    permission_classes = [IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    def post(self, request):
        assignment_id = request.data.get("assignment_id")
        student = request.user.student

        if not assignment_id:
            return Response({
                "status": "error",
                "message": "assignment_id is required"
            }, status=status.HTTP_400_BAD_REQUEST)

        # Find all submissions for this assignment for this student
        qs = SubmittedRecordings.objects.filter(
            assignment__id=assignment_id,
            student=student
        ).order_by("-created")

        last_submission = qs.first()

        if not last_submission:
            return Response({
                "status": "error",
                "message": "No submissions found for this assignment."
            }, status=status.HTTP_404_NOT_FOUND)

        # Delete the file from storage (optional but recommended)
        if last_submission.recording:
            last_submission.recording.delete(save=False)

        # Delete the submission entry
        last_submission.delete()

        return Response({
            "status": "success",
            "message": "Last submission deleted successfully."
        })


# ========== Quiz & Coloring Submissions ==========

@extend_schema(tags=["Submissions V2"])
@method_decorator(csrf_exempt, name="dispatch")
class QuizSubmissionAPIView(APIView):
    """API for submitting and retrieving quiz submissions"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    @extend_schema(
        description="Submit a quiz response and optionally update quiz status",
        request=QuizSubmissionCreateSerializer,
        responses=QuizSubmissionSerializer,
    )
    def post(self, request, assignment_id):
        """
        Submit a quiz response
        
        Request body:
        {
            "reading_content": <id>,
            "score_percent": <float: 0-100>,
            "question_attempts": [
                {
                    "question_id": <id>,
                    "attempts": <int>,
                    "hint_used": <bool>,
                    "first_selected_option": <id or null>,
                    "final_selected_option": <id>,
                    "score_awarded": <float>
                }
            ],
            "quiz_status": "quiz_unlocked" or "quiz_submitted" (optional)
        }
        
        Note: No validation on status transitions. Updates UserReadingProgress per-user.
        """
        try:
            try:
                assignment = Assignment.objects.get(id=assignment_id)
            except Assignment.DoesNotExist:
                return Response(
                    {"status": "failure", "message": "Assignment not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            try:
                student = request.user.student
            except (Student.DoesNotExist, AttributeError):
                return Response(
                    {"status": "failure", "message": "Student profile not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            serializer = QuizSubmissionCreateSerializer(
                data=request.data,
                context={"request": request, "assignment": assignment},
            )

            if not serializer.is_valid():
                return Response(
                    {"status": "failure", "message": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Idempotency check: return existing submission if already submitted
            reading_content_obj = serializer.validated_data.get("reading_content")
            existing = QuizSubmission.objects.filter(
                student=student, reading_content=reading_content_obj, assignment=assignment
            ).first()
            if existing:
                return Response(
                    {
                        "status": "success",
                        "message": "Quiz already submitted. Returning existing submission.",
                        "data": QuizSubmissionSerializer(existing).data,
                    },
                    status=status.HTTP_200_OK,
                )

            with transaction.atomic():
                submission = serializer.save()
                response_serializer = QuizSubmissionSerializer(submission)
                return Response(
                    {
                        "status": "success",
                        "message": "Quiz submitted successfully.",
                        "data": response_serializer.data,
                    },
                    status=status.HTTP_201_CREATED,
                )

        except IntegrityError:
            existing = QuizSubmission.objects.filter(
                student=student,
                reading_content=serializer.validated_data.get("reading_content"),
                assignment=assignment,
            ).first()
            return Response(
                {
                    "status": "success",
                    "message": "Quiz already submitted. Returning existing submission.",
                    "data": QuizSubmissionSerializer(existing).data if existing else {},
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            logger.error(
                f"Error in QuizSubmissionAPIView.post for assignment {assignment_id}: "
                f"{type(e).__name__}: {str(e)}",
                exc_info=True,
            )
            return Response(
                {"status": "failure", "message": "Failed to submit quiz. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @extend_schema(
        description="Get quiz submissions for an assignment",
        responses=QuizSubmissionSerializer(many=True),
    )
    def get(self, request, assignment_id):
        """Get quiz submissions (for logged-in student's submission or teacher view)"""
        try:
            assignment = Assignment.objects.get(id=assignment_id)
        except Assignment.DoesNotExist:
            return Response(
                {"status": "failure", "message": "Assignment not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Students can only see their own submission
        if hasattr(request.user, "student"):
            submissions = QuizSubmission.objects.filter(
                assignment=assignment, student=request.user.student
            )
        # Teachers can see all submissions for their assignment
        elif hasattr(request.user, "teacher"):
            if assignment.teacher != request.user.teacher:
                raise PermissionDenied("You can only view submissions for your own assignments.")
            submissions = QuizSubmission.objects.filter(assignment=assignment)
        else:
            raise PermissionDenied("Invalid user type.")

        serializer = QuizSubmissionSerializer(submissions, many=True)
        return Response(
            {
                "status": "success",
                "data": serializer.data,
            }
        )


@extend_schema(tags=["Submissions V2"])
@method_decorator(csrf_exempt, name="dispatch")
class ColoringSubmissionAPIView(APIView):
    """API for submitting and retrieving coloring submissions"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    @extend_schema(
        description="Submit a coloring artwork and optionally update coloring status",
        request=ColoringSubmissionCreateSerializer,
        responses=ColoringSubmissionSerializer,
    )
    def post(self, request, assignment_id):
        """
        Submit a coloring artwork
        
        Request body (form-data or multipart):
        {
            "reading_content": <id>,
            "colored_image": <file>,
            "coloring_status": "coloring_unlocked" or "coloring_submitted" (optional)
        }
        
        Note: No validation on status transitions. Updates UserReadingProgress per-user.
        """
        try:
            try:
                assignment = Assignment.objects.get(id=assignment_id)
            except Assignment.DoesNotExist:
                return Response(
                    {"status": "failure", "message": "Assignment not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            try:
                student = request.user.student
            except (Student.DoesNotExist, AttributeError):
                return Response(
                    {"status": "failure", "message": "Student profile not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            serializer = ColoringSubmissionCreateSerializer(
                data=request.data,
                context={"request": request, "assignment": assignment},
            )

            if not serializer.is_valid():
                return Response(
                    {"status": "failure", "message": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            with transaction.atomic():
                submission = serializer.save()
                response_serializer = ColoringSubmissionSerializer(submission)
                return Response(
                    {
                        "status": "success",
                        "message": "Coloring artwork submitted successfully.",
                        "data": response_serializer.data,
                    },
                    status=status.HTTP_201_CREATED,
                )

        except Exception as e:
            logger.error(
                f"Error in ColoringSubmissionAPIView.post for assignment {assignment_id}: "
                f"{type(e).__name__}: {str(e)}",
                exc_info=True,
            )
            return Response(
                {"status": "failure", "message": "Failed to submit coloring artwork. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @extend_schema(
        description="Get coloring submissions for an assignment",
        responses=ColoringSubmissionSerializer(many=True),
    )
    def get(self, request, assignment_id):
        """Get coloring submissions (for logged-in student's submission or teacher view)"""
        try:
            assignment = Assignment.objects.get(id=assignment_id)
        except Assignment.DoesNotExist:
            return Response(
                {"status": "failure", "message": "Assignment not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Students can only see their own submission
        if hasattr(request.user, "student"):
            submissions = ColoringSubmission.objects.filter(
                assignment=assignment, student=request.user.student
            )
        # Teachers can see all submissions for their assignment
        elif hasattr(request.user, "teacher"):
            if assignment.teacher != request.user.teacher:
                raise PermissionDenied("You can only view submissions for your own assignments.")
            submissions = ColoringSubmission.objects.filter(assignment=assignment)
        else:
            raise PermissionDenied("Invalid user type.")

        serializer = ColoringSubmissionSerializer(submissions, many=True)
        return Response(
            {
                "status": "success",
                "data": serializer.data,
            }
        )
