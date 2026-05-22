import json
from collections import OrderedDict
from datetime import datetime, timedelta

import xlsxwriter
from django.contrib.postgres.expressions import ArraySubquery
from django.db.models import Case, CharField, Count, Exists, F, OuterRef, Q, Value, When
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet
from rest_framework_simplejwt.authentication import JWTAuthentication

from praccel.assignment.api.serializers import (
    AssignmentSerializer,
    ReadingContentSerializer,
    StudentReadingContentMapSerializer,
    SubmittedRecordingsReviewSerializer,
    SubmittedRecordingsSerializer,
    WordContentAudioSerializer,
)
from praccel.assignment.forms import StudentTimeFrameForm, TeacherTimeFrameForm
from praccel.assignment.models import (
    PART_OF_SPEECH_CHOICES,
    Assignment,
    Meaning,
    QuizQuestion,
    QuizQuestionOption,
    ReadingContent,
    ReadingContentMeaningMapping,
    ReadingContentWordsMapping,
    Student,
    StudentQuizMap,
    StudentQuizResponse,
    StudentReadingContentMap,
    SubmittedRecordings,
    WordContentAudios,
)
from praccel.assignment.utils import get_mistake_word_indexes
from praccel.core.email_service import EmailService
from praccel.notification.fcm import notify_user_all_devices, push_assignment_notification
from praccel.school.models import Section, Standard, TextbookChapter
from praccel.users.models import Teacher


@extend_schema(tags=["Assignments"])
class AssignmentViewSet(ModelViewSet):
    queryset = Assignment.objects.all()
    serializer_class = AssignmentSerializer

    def get_queryset(self):
        if hasattr(self.request.user, "student"):
            current_academic_year = self.request.user.student.standard.academic_year
            return (
                self.queryset.filter(
                    students__id=self.request.user.student.id,
                    academic_year=current_academic_year,
                )
                .annotate(
                    scores=ArraySubquery(
                        SubmittedRecordings.objects.filter(
                            student=self.request.user.student.id,
                            assignment_id=OuterRef("id"),
                        ).values_list("score", flat=True)
                    ),
                    student_status_counts=Count(
                        "assignment_submitted_recordings",
                        filter=Q(
                            assignment_submitted_recordings__assignment_id=F("id"),
                            assignment_submitted_recordings__student_id=self.request.user.student.id,
                            assignment_submitted_recordings__is_submitted=True,
                        ),
                    ),
                    # 🟢 NEW FIELD: count attempts by this student for this assignment
                    attempt_count=Count(
                        "assignment_submitted_recordings",
                        filter=Q(
                            assignment_submitted_recordings__assignment_id=F("id"),
                            assignment_submitted_recordings__student_id=self.request.user.student.id,
                        ),
                    ),
                )
                .annotate(
                    student_status=Case(
                        When(student_status_counts__gte=1, then=Value("Submitted")),
                        default=Value("Not Submitted"),
                        output_field=CharField(),
                    )
                )
                .order_by("-given_date")
            )

        elif hasattr(self.request.user, "teacher"):
            filters = Q(teacher_id=self.request.user.teacher.id)

            # Get current academic year from standard if available
            current_academic_year = None
            if self.request.query_params.get("standard"):
                standard = Standard.objects.filter(
                    name=self.request.query_params.get("standard")
                ).first()
                if standard:
                    current_academic_year = standard.academic_year
                    filters &= Q(standard=standard)

            if self.request.query_params.get("section"):
                filters &= Q(section__name=self.request.query_params.get("section"))

            return self.queryset.filter(filters)
        
        else:
            # User is authenticated but has neither student nor teacher profile
            # Return empty queryset
            return self.queryset.none()

    # Updated `get_serializer_context`
    def get_serializer_context(self):
        context = super().get_serializer_context()
        # Add section to context for teacher users
        if hasattr(self.request.user, "teacher"):
            assignment_id = None
            if self.action == "student_wise_reading_contents":
                # For student_wise_reading_contents action, get assignment_id from request.data
                assignment_id = self.request.data.get("assignment_id")
            elif self.request.query_params.get("assignment_id"):
                # For other actions, try to get from query params
                assignment_id = self.request.query_params.get("assignment_id")

            if assignment_id:
                assignment = Assignment.objects.filter(id=assignment_id).first()
                if assignment:
                    context["section"] = assignment.section
        return context

    # Added `to_representation`
    def to_representation(self, instance):
        assignment_data = super().to_representation(instance)
        request = self.context.get("request")

        if request and hasattr(request, "user"):
            if hasattr(request.user, "student"):
                context_with_assignment = self.context.copy()
                context_with_assignment['assignment'] = instance
                reading_contents_data = ReadingContentSerializer(
                    instance.reading_contents.filter(
                        reading_content_for_assignments_or_students__student=request.user.student,
                        reading_content_for_assignments_or_students__assignment_id=instance.id,
                    ),
                    many=True,
                    context=context_with_assignment,
                ).data
                assignment_data["reading_contents"] = reading_contents_data
            elif hasattr(request.user, "teacher"):
                # For teachers, pass the section and assignment in context
                context_with_assignment = {"request": request, "section": instance.section, "assignment": instance}
                reading_contents_data = ReadingContentSerializer(
                    instance.reading_contents.all(),
                    many=True,
                    context=context_with_assignment,
                ).data
                assignment_data["reading_contents"] = reading_contents_data
        return assignment_data

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        filters = None
        if hasattr(self.request.user, "student"):
            filters = Q(students=self.request.user.student)
        elif request.query_params.get("student_id"):
            filters = Q(students=request.query_params.get("student_id"))
        elif hasattr(self.request.user, "teacher"):
            filters = Q(teacher=self.request.user.teacher)

        # Handle paginated and non-paginated data differently
        if isinstance(response.data, dict) and "results" in response.data:
            original_results = response.data["results"]
            count = response.data.get("count")
            next_page = response.data.get("next")
            previous_page = response.data.get("previous")
        else:
            original_results = response.data
            count = len(original_results)
            next_page = None
            previous_page = None

        standard_sections = (
            self.queryset.filter(filters)
            .order_by("standard__name", "section__name")
            .distinct()
            .values("standard__name", "section__name")
        )
        # Convert names to strings
        standard_sections = [
            {
                "standard__name": str(s["standard__name"]),
                "section__name": str(s["section__name"]),
            }
            for s in standard_sections
        ]

        # New structured response
        response.data = {
            "count": count,
            "next": next_page,
            "previous": previous_page,
            "results": {
                "standard_sections": list(standard_sections),
                "assignments": original_results,
            },
        }

        return response

    @action(
        methods=["post"],
        detail=False,
        url_path="student-wise-reading-contents",
        url_name="student_wise_reading_contents",
    )
    def student_wise_reading_contents(self, request, *args, **kwargs):
        assignment_id = request.data.get("assignment_id")
        queryset = self.get_queryset()  # This will now filter by academic_year
        assignment = queryset.get(id=assignment_id)
        student_mappings = assignment.student_wise_reading_contents.all().annotate(
            is_submitted=Exists(
                SubmittedRecordings.objects.filter(
                    reading_content_id=OuterRef("reading_content_id"),
                    student_id=OuterRef("student_id"),
                    assignment_id=OuterRef("assignment_id"),
                    is_submitted=True,
                )
            )
        )

        # Update context to include section for teacher users
        context = self.get_serializer_context()
        if hasattr(request.user, "teacher"):
            context["section"] = assignment.section

        students_data = StudentReadingContentMapSerializer(
            student_mappings, many=True, context=context
        ).data
        return Response(
            data=students_data,
            status=status.HTTP_200_OK,
        )

    @action(["GET"], detail=False, url_path="get-word-audio", url_name="get_word_audio")
    def get_word_audio(self, request):
        try:
            # Get parameters from query string instead of body for GET request
            reading_content_id = request.GET.get("reading_content_id")
            index = request.GET.get("index")

            if not reading_content_id or not index:
                return Response(
                    {"error": "Missing required parameters"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            reading_content = ReadingContent.objects.get(id=reading_content_id)
            # print(reading_content)
            word_mapping = ReadingContentWordsMapping.objects.get(
                reading_content=reading_content, index=index
            )
            # print(word_mapping)
            default_audio = WordContentAudios.objects.filter(
                word_content=word_mapping.word_content, default=True
            ).first()
            # print(default_audio)
            if default_audio:
                audio_url = WordContentAudioSerializer(default_audio).data[
                    "expert_audio"
                ]
                # print(audio_url)
                return Response({"type": "word_audio_response", "audio_url": audio_url})

            return Response(
                {"error": "Audio not found"}, status=status.HTTP_404_NOT_FOUND
            )

        except ReadingContentWordsMapping.DoesNotExist:
            return Response(
                {"error": "Word mapping not found"}, status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def check_and_alert_low_content(
        self, student, available_contents, suitable_contents, assigned_content_ids
    ):
        """
        Check if student is running low on reading content and send alert if needed
        """
        # Calculate remaining unassigned content
        unassigned_suitable = suitable_contents.exclude(id__in=assigned_content_ids)
        remaining_count = unassigned_suitable.count()

        # Alert threshold - when 5 or fewer content items remain
        if remaining_count <= 5:
            teacher_email = self.request.user.email
            student_name = f"{student.first_name} {student.last_name}"
            standard_name = student.reading_standard.name

            # Send low content alert to teacher
            EmailService.send_low_content_alert(
                teacher_email=teacher_email,
                student_name=student_name,
                standard_name=standard_name,
                remaining_count=remaining_count,
            )

    @action(methods=["post"], detail=False)
    def assign(self, request):

        try:
            teacher = self.request.user.teacher
        except Exception:
            raise PermissionDenied(detail="Only Teacher can assign tasks")

        number_of_unassigned_students = 0
        school_branch = self.request.user.teacher.school_branch.name

        # These lists will track the results for ALL assignment types
        assignment_summary = []
        unassigned_students_details = []
        successful_assignments = 0
        successful_student_assignments = (
            0  # ADD THIS LINE - Track total successful student assignments
        )

        def assign_quiz(student, assignment, reading_content):
            quiz_question = QuizQuestion.objects.filter(reading_content=reading_content)
            for question in quiz_question:
                StudentQuizMap.objects.create(
                    student=student, assignment=assignment, quiz_question=question
                )

        for standard_section in request.data.get("standard_sections"):
            standard = (
                Standard.objects.filter(
                    name=int(standard_section.get("standard")),
                    sections__teachers__in=[teacher.id],
                )
                .distinct()
                .first()
            )
            standard_name = standard_section.get("standard")
            section_name = standard_section.get("section")

            if not standard:
                assignment_summary.append(
                    {
                        "standard": str(standard_name),
                        "section": section_name,
                        "status": "Failed",
                        "reason": f"Standard '{standard_name}' not found or you are not assigned to it.",
                    }
                )
                continue

            section = Section.objects.get(
                standard=standard,
                name=standard_section.get("section"),
                teachers__in=[teacher.id],
            )

            if section.deactivate_date and timezone.now() > section.deactivate_date:
                return Response(
                    {
                        "detail": f"Cannot assign: The section '{standard.name}{section.name}' has been deactivated on {section.deactivate_date.date()}."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            students_of_a_section = Student.objects.filter(
                section=section, standard__name=standard.name, is_paused=False
            )

            type = standard_section.get("type")

            if type == "passage":
                bulk_assign_count = teacher.number_of_story_passages_for_bulk_assign

                # Track problematic students for this section
                section_problematic_students = []
                section_student_assignments = (
                    {}
                )  # Will store assignments for each student

                if not students_of_a_section:
                    assignment_summary.append(
                        {
                            "standard": str(standard.name),
                            "section": section.name,
                            "status": "Skipped",
                            "reason": "Section has no students.",
                        }
                    )
                    continue

                # Check each student individually and collect all problems
                for student in students_of_a_section:
                    available_contents = ReadingContent.objects.filter(
                        standard__name=student.reading_standard.name,
                        type="passage",
                        active=True,
                        textbook_listening=False,
                    ).order_by("sequence_number")

                    suitable_contents = available_contents.filter(
                        wcpm_map__standard__name=student.reading_standard.name,
                        wcpm_map__min_wcpm__lte=student.avg_wcpm,
                        wcpm_map__max_wcpm__gt=student.avg_wcpm,
                    )

                    # Check if student has suitable contents
                    if not suitable_contents.exists():
                        section_problematic_students.append(
                            {
                                "student": student,
                                "reason": "This user does not have a proper reading class linked to their WCPM.",
                            }
                        )
                        continue

                    # Find recent assignment
                    recent_assignment = (
                        StudentReadingContentMap.objects.filter(
                            student=student,
                            assignment__academic_year=standard.academic_year,
                            reading_content__standard__name=student.reading_standard.name,
                            reading_content__wcpm_map__min_wcpm__lte=student.avg_wcpm,
                            reading_content__wcpm_map__max_wcpm__gt=student.avg_wcpm,
                        )
                        .order_by("-assignment__given_date")
                        .first()
                    )

                    if recent_assignment:
                        previous_wcpm = recent_assignment.reading_content.wcpm_map
                        current_wcpm_still_in_range = (
                            previous_wcpm is not None
                            and previous_wcpm.min_wcpm
                            <= student.avg_wcpm
                            < previous_wcpm.max_wcpm
                        )
                        if previous_wcpm and not current_wcpm_still_in_range:
                            next_contents = suitable_contents.order_by(
                                "sequence_number"
                            )
                        else:
                            next_contents = suitable_contents.filter(
                                sequence_number__gt=recent_assignment.reading_content.sequence_number
                            ).order_by("sequence_number")
                            if not next_contents.exists():
                                next_contents = suitable_contents.order_by(
                                    "sequence_number"
                                )
                    else:
                        next_contents = suitable_contents.order_by("sequence_number")

                    # Find available passages for this student
                    already_assigned_ids = set(
                        StudentReadingContentMap.objects.filter(
                            student=student,
                            assignment__academic_year=standard.academic_year,
                        ).values_list("reading_content_id", flat=True)
                    )

                    passages_to_add = []
                    for content in next_contents:
                        if len(passages_to_add) >= bulk_assign_count:
                            break
                        if content.id not in already_assigned_ids:
                            passages_to_add.append(content)

                    if not passages_to_add:
                        section_problematic_students.append(
                            {
                                "student": student,
                                "reason": "No new passages are available for this user at their current reading level.",
                            }
                        )
                        continue

                    # Store successful assignment data for this student
                    section_student_assignments[student.id] = passages_to_add

                # If any student has problems, fail the entire section
                if section_problematic_students:
                    # Add all problematic students to the details
                    for problematic_student_info in section_problematic_students:
                        student = problematic_student_info["student"]
                        reason = problematic_student_info["reason"]
                        unassigned_students_details.append(
                            {
                                "student_id": student.id,
                                "student_username": student.user.username,
                                "section": section.name,
                                "standard": str(standard.name),
                                "reason": reason,
                            }
                        )

                    # Create failure summary with details about all problematic students
                    problematic_usernames = [
                        ps["student"].user.username
                        for ps in section_problematic_students
                    ]
                    failure_reason = f"Assignment failed for section {standard.name}{section.name} because {len(section_problematic_students)} student(s) have issues: {', '.join(problematic_usernames)}"

                    assignment_summary.append(
                        {
                            "standard": str(standard.name),
                            "section": section.name,
                            "status": "Failed",
                            "reason": failure_reason,
                        }
                    )
                    number_of_unassigned_students += len(students_of_a_section)
                    continue

                # If we reach here, all students can be assigned successfully
                # Collect all unique passages needed for the assignment
                passages_for_assignment = set()
                for student_passages in section_student_assignments.values():
                    passages_for_assignment.update(student_passages)

                # Create assignment and add all passages
                assignment = Assignment.objects.create(
                    standard=standard,
                    section=section,
                    teacher=teacher,
                    type=type,
                    academic_year=standard.academic_year,
                )

                if passages_for_assignment:
                    assignment.reading_contents.add(*list(passages_for_assignment))

                # Now create StudentReadingContentMap for each student with their specific passages
                students_assigned_count = 0  # Track students assigned in this section
                for student in students_of_a_section:
                    student_passages = section_student_assignments.get(student.id, [])
                    if student_passages:  # Only count if student actually got passages
                        students_assigned_count += 1
                        for content in student_passages:
                            # Create StudentReadingContentMap
                            StudentReadingContentMap.objects.create(
                                student=student,
                                assignment=assignment,
                                reading_content=content,
                            )
                            # Assign quiz
                            # assign_quiz(student, assignment, content)
                            push_assignment_notification(student, content, assignment, "passage")

                successful_student_assignments += (
                    students_assigned_count  # ADD THIS LINE
                )
                successful_assignments += 1
                assignment_summary.append(
                    {
                        "standard": str(standard.name),
                        "section": section.name,
                        "status": "Success",
                        "students_assigned": students_assigned_count,  # Optional: add count per section
                    }
                )

            elif type == "textbook":
                textbook_chapter_id = standard_section.get("textbook_chapter")
                if not textbook_chapter_id:
                    assignment_summary.append(
                        {
                            "standard": str(standard.name),
                            "section": section.name,
                            "status": "Failed",
                            "reason": "textbook_chapter ID was not provided in the request.",
                        }
                    )
                    number_of_unassigned_students += len(students_of_a_section)
                    continue

                try:
                    textbook_chapter = TextbookChapter.objects.get(
                        id=textbook_chapter_id
                    )
                except TextbookChapter.DoesNotExist:
                    assignment_summary.append(
                        {
                            "standard": str(standard.name),
                            "section": section.name,
                            "status": "Failed",
                            "reason": f"TextbookChapter with id {textbook_chapter_id} does not exist.",
                        }
                    )
                    number_of_unassigned_students += len(students_of_a_section)
                    continue

                reading_contents = ReadingContent.objects.filter(
                    textbook_chapter=textbook_chapter,
                    type="textbook",
                    active=True,
                    textbook_listening=False,
                ).order_by("sequence_number")

                if not reading_contents.exists():
                    assignment_summary.append(
                        {
                            "standard": str(standard.name),
                            "section": section.name,
                            "status": "Failed",
                            "reason": f"No reading contents available for chapter '{textbook_chapter.title}'.",
                        }
                    )
                    number_of_unassigned_students += len(students_of_a_section)
                    continue

                latest_assignment = (
                    Assignment.objects.filter(
                        standard=standard,
                        section=section,
                        type="textbook",
                        reading_contents__textbook_chapter=textbook_chapter,
                        academic_year=standard.academic_year,
                    )
                    .order_by("-given_date")
                    .first()
                )

                last_sequence_number = 0
                if latest_assignment and latest_assignment.reading_contents.exists():
                    last_content = latest_assignment.reading_contents.last()
                    if last_content and last_content.sequence_number is not None:
                        last_sequence_number = last_content.sequence_number

                # Try to get the next passage in sequence
                next_reading_content = reading_contents.filter(
                    sequence_number__gt=last_sequence_number
                ).first()

                # If no next passage found, rotate back to the beginning
                if not next_reading_content:
                    next_reading_content = reading_contents.first()
                    rotation_message = " (Rotated back to beginning of chapter)"
                else:
                    rotation_message = ""

                # This should never happen now, but keeping as safety check
                if not next_reading_content:
                    assignment_summary.append(
                        {
                            "standard": str(standard.name),
                            "section": section.name,
                            "status": "Failed",
                            "reason": f"No reading contents available for chapter '{textbook_chapter.title}'.",
                        }
                    )
                    number_of_unassigned_students += len(students_of_a_section)
                    continue

                assignment = Assignment.objects.create(
                    standard=standard,
                    section=section,
                    teacher=teacher,
                    type=type,
                    academic_year=standard.academic_year,
                )
                assignment.reading_contents.add(next_reading_content)

                # Create StudentReadingContentMap for all students in the section
                students_assigned_count = 0
                for student in students_of_a_section:
                    StudentReadingContentMap.objects.create(
                        student=student,
                        assignment=assignment,
                        reading_content=next_reading_content,
                    )
                    # Assign quiz
                    # assign_quiz(student, assignment, next_reading_content)
                    push_assignment_notification(student, next_reading_content, assignment, "textbook passage")

                    students_assigned_count += 1

                successful_student_assignments += students_assigned_count
                successful_assignments += 1
                assignment_summary.append(
                    {
                        "standard": str(standard.name),
                        "section": section.name,
                        "status": "Success",
                        "detail": f"Assigned passage '{next_reading_content.title}' from chapter '{textbook_chapter.title}'{rotation_message}.",
                        "students_assigned": students_assigned_count,
                    }
                )

        total_sections = len(request.data.get("standard_sections"))
        if successful_assignments == total_sections:
            detail_message = "All assignments were successful."
        else:
            # Sending failed assignment creation details admins .
            EmailService.send_assignement_creation_failed_alert(
                teacher.user.username,
                school_branch,
                assignment_summary,
                number_of_unassigned_students,
                unassigned_students_details,
            )

            if successful_assignments == 0:
                detail_message = "All assignments failed."
            else:
                detail_message = "Assignments completed with some failures."

        return Response(
            {
                "detail": detail_message,
                "assignment_summary": assignment_summary,
                "number_of_unassigned_students": number_of_unassigned_students,
                "unassigned_students": unassigned_students_details,
                "total_successful_student_assignments": successful_student_assignments,  # ADD THIS LINE
            },
            status=status.HTTP_200_OK,
        )

    @action(methods=["post"], detail=False)
    def assign_to_student(self, request):
        teacher = self.request.user.teacher

        # Validate required parameters
        student_id = request.data.get("student_id")
        assignment_type = request.data.get("type")

        if not student_id:
            return Response(
                {"detail": "student_id is required"}, status=status.HTTP_400_BAD_REQUEST
            )

        if not assignment_type:
            return Response(
                {"detail": "type is required"}, status=status.HTTP_400_BAD_REQUEST
            )

        # Get the student object
        try:
            student = Student.objects.get(id=student_id)
        except Student.DoesNotExist:
            return Response(
                {"detail": f"Student with id {student_id} does not exist"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Ensure teacher has permission to assign to this student
        if not student.section.teachers.filter(id=teacher.id).exists():
            return Response(
                {"detail": "You do not have permission to assign to this student"},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Helper function for quiz assignment
        def assign_quiz(student, assignment, reading_content):
            quiz_questions = QuizQuestion.objects.filter(
                reading_content=reading_content
            )
            for question in quiz_questions:
                StudentQuizMap.objects.create(
                    student=student, assignment=assignment, quiz_question=question
                )

        # Handle assignment based on type
        if assignment_type == "passage":
            # Create assignment
            assignment = Assignment.objects.create(
                standard=student.standard,
                section=student.section,
                teacher=teacher,
                type=assignment_type,
                academic_year=student.standard.academic_year,
            )

            # Find appropriate content
            available_contents = ReadingContent.objects.filter(
                standard__name=student.reading_standard.name,
                type="passage",
                active=True,
                textbook_listening=False,
            ).order_by("sequence_number")

            suitable_contents = available_contents.filter(
                wcpm_map__standard__name=student.reading_standard.name,
                wcpm_map__min_wcpm__lte=student.avg_wcpm,
                wcpm_map__max_wcpm__gt=student.avg_wcpm,
            )

            if not suitable_contents.exists():
                suitable_contents = available_contents

            # Check recent assignments to determine next content
            recent_assignment = (
                StudentReadingContentMap.objects.filter(
                    student=student,
                    assignment__academic_year=student.standard.academic_year,
                    reading_content__standard__name=student.reading_standard.name,
                    reading_content__wcpm_map__min_wcpm__lte=student.avg_wcpm,
                    reading_content__wcpm_map__max_wcpm__gt=student.avg_wcpm,
                )
                .order_by("-assignment__given_date")
                .first()
            )

            if recent_assignment:
                previous_wcpm = recent_assignment.reading_content.wcpm_map

                current_wcpm_still_in_range = (
                    previous_wcpm is not None
                    and previous_wcpm.min_wcpm
                    <= student.avg_wcpm
                    < previous_wcpm.max_wcpm
                )

                if previous_wcpm and not current_wcpm_still_in_range:
                    next_contents = suitable_contents.order_by("sequence_number")
                else:
                    next_contents = suitable_contents.filter(
                        sequence_number__gt=recent_assignment.reading_content.sequence_number
                    ).order_by("sequence_number")

                    if not next_contents.exists():
                        next_contents = suitable_contents.order_by("sequence_number")
            else:
                next_contents = suitable_contents.order_by("sequence_number")

            if not next_contents.exists():
                return Response(
                    {"detail": "No suitable content available for this student"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get how many passages to assign
            bulk_assign_count = request.data.get(
                "content_count", teacher.number_of_story_passages_for_bulk_assign
            )
            assigned_content_ids = set()
            content_assigned = False

            # Check for low content
            self.check_and_alert_low_content(
                student=student,
                available_contents=available_contents,
                suitable_contents=suitable_contents,
                assigned_content_ids=assigned_content_ids,
            )

            # Assign content
            for i, reading_content in enumerate(next_contents):
                if i >= bulk_assign_count:
                    break

                if reading_content.id in assigned_content_ids:
                    continue

                already_assigned = StudentReadingContentMap.objects.filter(
                    student=student,
                    reading_content=reading_content,
                    assignment__academic_year=student.standard.academic_year,
                ).exists()

                if not already_assigned:
                    assignment.reading_contents.add(reading_content)
                    assign_quiz(student, assignment, reading_content)
                    StudentReadingContentMap.objects.create(
                        student=student,
                        assignment=assignment,
                        reading_content=reading_content,
                    )
                    assigned_content_ids.add(reading_content.id)
                    content_assigned = True

            if not content_assigned:
                return Response(
                    {"detail": "Failed to assign new content to the student"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        elif assignment_type == "textbook":
            textbook_chapter_id = request.data.get("textbook_chapter")
            if not textbook_chapter_id:
                return Response(
                    {"detail": "textbook_chapter is required for textbook assignments"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                textbook_chapter = TextbookChapter.objects.get(id=textbook_chapter_id)
            except TextbookChapter.DoesNotExist:
                return Response(
                    {
                        "detail": f"TextbookChapter with id {textbook_chapter_id} does not exist"
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            reading_contents = ReadingContent.objects.filter(
                textbook_chapter=textbook_chapter,
                type="textbook",
                active=True,
                textbook_listening=False,
            ).order_by("sequence_number")

            if not reading_contents.exists():
                return Response(
                    {"detail": "No content available for this textbook chapter"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Handle assignment based on teacher preference
            if teacher.assign_all_passages_of_textbook_chapter:
                assigned_count = 0
                for reading_content in reading_contents:
                    existing_assignment = StudentReadingContentMap.objects.filter(
                        student=student,
                        reading_content=reading_content,
                        assignment__academic_year=student.standard.academic_year,
                    ).exists()

                    if not existing_assignment:
                        assignment = Assignment.objects.create(
                            standard=student.standard,
                            section=student.section,
                            teacher=teacher,
                            type=assignment_type,
                            academic_year=student.standard.academic_year,
                        )
                        assignment.reading_contents.add(reading_content)
                        assign_quiz(student, assignment, reading_content)
                        StudentReadingContentMap.objects.create(
                            student=student,
                            assignment=assignment,
                            reading_content=reading_content,
                        )
                        assigned_count += 1

                if assigned_count == 0:
                    return Response(
                        {
                            "detail": "Student already has all content from this chapter assigned"
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            else:
                # Only assign the next reading content
                latest_assignment = (
                    StudentReadingContentMap.objects.filter(
                        student=student,
                        reading_content__textbook_chapter=textbook_chapter,
                        assignment__academic_year=student.standard.academic_year,
                    )
                    .order_by("-assignment__given_date")
                    .first()
                )

                last_sequence_number = (
                    latest_assignment.reading_content.sequence_number
                    if latest_assignment
                    else 0
                )

                next_reading_content = reading_contents.filter(
                    sequence_number__gt=last_sequence_number
                ).first()

                if not next_reading_content:
                    return Response(
                        {
                            "detail": "No further content available for this student in this chapter"
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                assignment = Assignment.objects.create(
                    standard=student.standard,
                    section=student.section,
                    teacher=teacher,
                    type=assignment_type,
                    academic_year=student.standard.academic_year,
                )
                assignment.reading_contents.add(next_reading_content)
                assign_quiz(student, assignment, next_reading_content)
                StudentReadingContentMap.objects.create(
                    student=student,
                    assignment=assignment,
                    reading_content=next_reading_content,
                )
        else:
            return Response(
                {"detail": f"Unsupported assignment type: {assignment_type}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {"detail": "Assignment successfully created for the student"},
            status=status.HTTP_200_OK,
        )

    @action(
        methods=["post"],
        detail=False,
        url_path="assignment-submissions-by-students",
        url_name="assignment_submissions_by_students",
    )
    def assignment_submissions_by_students(self, request, *args, **kwargs):
        assignment_id = request.data.get("assignment_id")
        assignment = Assignment.objects.get(code=assignment_id)
        students = assignment.students.all()
        total_students = students.count()
        read_counts = students.filter(
            students_submitted_recordings__assignment__in=[assignment],
            students_submitted_recordings__is_submitted=True,
        ).count()
        students_data = (
            students.annotate(
                submitted_counts=Count(
                    "students_submitted_recordings",
                    filter=Q(
                        students_submitted_recordings__assignment__code=assignment_id
                    ),
                )
            )
            .order_by("user__name")
            .values("id", "user__name", "submitted_counts")
        )
        return Response(
            data={
                "assignment_id": assignment_id,
                "standard_section": f"{assignment.standard.name}{assignment.section.name}",
                "total_students": total_students,
                "read_counts": read_counts,
                "unread_counts": total_students - read_counts,
                "students": students_data,
            },
            status=status.HTTP_200_OK,
        )

    # In your AssignmentViewSet, replace the entire assign_individual action with this:

    @action(methods=["post"], detail=False)
    def assign_individual(self, request):
        """
        API endpoint to assign an individual assignment to a specific student.
        Can handle a single specific content ID, a list of content IDs, or automatic selection.

        Required data:
        - student_username: Username of the student
        - teacher_username: Username of the teacher
        - type: Type of assignment ('passage' or 'textbook')

        Optional data:
        - reading_content_id: ID of a single specific reading content.
        - reading_content_ids: A list of specific reading content IDs, e.g., [101, 102].
        (Provide either reading_content_id, reading_content_ids, or neither for automatic selection)
        """
        try:
            # --- User and Permission validation ---
            teacher_username = request.data.get("teacher_username")
            if not teacher_username:
                return Response(
                    {"detail": "Teacher username is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            teacher = Teacher.objects.filter(user__username=teacher_username).first()
            if not teacher:
                return Response(
                    {
                        "detail": f"Teacher with username {teacher_username} does not exist"
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            student_username = request.data.get("student_username")
            if not student_username:
                return Response(
                    {"detail": "Student username is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            student = Student.objects.filter(user__username=student_username).first()
            if not student:
                return Response(
                    {
                        "detail": f"Student with username {student_username} does not exist"
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            if not Section.objects.filter(
                teachers__in=[teacher.id], id=student.section.id
            ).exists():
                return Response(
                    {"detail": "Teacher doesn't have access to this student"},
                    status=status.HTTP_403_FORBIDDEN,
                )

            assignment_type = request.data.get("type")
            if not assignment_type or assignment_type not in ["passage", "textbook"]:
                return Response(
                    {
                        "detail": "Valid assignment type (passage or textbook) is required"
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            section = student.section
            standard = student.standard

            # --- Logic to handle single, multiple, or no IDs ---
            reading_content_id = request.data.get("reading_content_id")
            reading_content_ids = request.data.get("reading_content_ids")

            if reading_content_id and reading_content_ids:
                return Response(
                    {
                        "detail": "Please provide either 'reading_content_id' or 'reading_content_ids', not both."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            id_list = []
            if reading_content_ids:
                if not isinstance(reading_content_ids, list):
                    return Response(
                        {"detail": "'reading_content_ids' must be a list."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                id_list = reading_content_ids
            elif reading_content_id:
                id_list = [reading_content_id]

            # --- Create the main Assignment object ---
            assignment = Assignment.objects.create(
                standard=standard,
                section=section,
                teacher=teacher,
                type=assignment_type,
                academic_year=standard.academic_year,
            )

            # Helper function for quizzes
            def assign_quiz(student, assignment, reading_content):
                quiz_questions = QuizQuestion.objects.filter(
                    reading_content=reading_content
                )
                for question in quiz_questions:
                    StudentQuizMap.objects.create(
                        student=student, assignment=assignment, quiz_question=question
                    )

            # --- Main Logic Branches ---

            # SCENARIO 1: Specific content ID(s) were provided
            if id_list:
                reading_contents = ReadingContent.objects.filter(
                    id__in=id_list, type=assignment_type, active=True
                )

                found_ids = set(reading_contents.values_list("id", flat=True))
                missing_ids = set(id_list) - found_ids
                if missing_ids:
                    assignment.delete()
                    return Response(
                        {
                            "detail": f"The following content IDs were not found or are inactive/wrong type: {list(missing_ids)}"
                        },
                        status=status.HTTP_404_NOT_FOUND,
                    )

                for content in reading_contents:
                    assignment.reading_contents.add(content)
                    StudentReadingContentMap.objects.create(
                        student=student,
                        assignment=assignment,
                        reading_content=content,
                    )
                    assign_quiz(student, assignment, content)

            # SCENARIO 2: No specific content ID was provided, so select automatically
            else:
                if assignment_type == "passage":
                    # This is your original auto-selection logic for passages
                    available_contents = ReadingContent.objects.filter(
                        standard__name=student.reading_standard.name,
                        type="passage",
                        active=True,
                        textbook_listening=False,
                    ).order_by("sequence_number")

                    suitable_contents = available_contents.filter(
                        wcpm_map__standard__name=student.reading_standard.name,
                        wcpm_map__min_wcpm__lte=student.avg_wcpm,
                        wcpm_map__max_wcpm__gt=student.avg_wcpm,
                    )

                    if not suitable_contents.exists():
                        suitable_contents = available_contents

                    recent_assignment = (
                        StudentReadingContentMap.objects.filter(
                            student=student,
                            assignment__academic_year=standard.academic_year,
                            reading_content__standard__name=student.reading_standard.name,
                            reading_content__wcpm_map__min_wcpm__lte=student.avg_wcpm,
                            reading_content__wcpm_map__max_wcpm__gt=student.avg_wcpm,
                        )
                        .order_by("-assignment__given_date")
                        .first()
                    )

                    if recent_assignment:
                        previous_wcpm = recent_assignment.reading_content.wcpm_map
                        current_wcpm_still_in_range = (
                            previous_wcpm is not None
                            and previous_wcpm.min_wcpm
                            <= student.avg_wcpm
                            < previous_wcpm.max_wcpm
                        )
                        if previous_wcpm and not current_wcpm_still_in_range:
                            next_contents = suitable_contents.order_by(
                                "sequence_number"
                            )
                        else:
                            next_contents = suitable_contents.filter(
                                sequence_number__gt=recent_assignment.reading_content.sequence_number
                            ).order_by("sequence_number")
                            if not next_contents.exists():
                                next_contents = suitable_contents.order_by(
                                    "sequence_number"
                                )
                    else:
                        next_contents = suitable_contents.order_by("sequence_number")

                    if not next_contents.exists():
                        assignment.delete()
                        return Response(
                            {
                                "detail": "No suitable reading content available for this student"
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                    content_assigned = False
                    for reading_content in next_contents:
                        already_assigned = StudentReadingContentMap.objects.filter(
                            student=student,
                            reading_content=reading_content,
                            assignment__academic_year=standard.academic_year,
                        ).exists()

                        if not already_assigned:
                            assignment.reading_contents.add(reading_content)
                            assign_quiz(student, assignment, reading_content)
                            StudentReadingContentMap.objects.create(
                                student=student,
                                assignment=assignment,
                                reading_content=reading_content,
                            )
                            content_assigned = True
                            break

                    if not content_assigned:
                        assignment.delete()
                        return Response(
                            {
                                "detail": "All suitable content has already been assigned to this student"
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                elif assignment_type == "textbook":
                    # This is your original auto-selection logic for textbooks
                    textbook_chapter_id = request.data.get("textbook_chapter_id")
                    if not textbook_chapter_id:
                        assignment.delete()
                        return Response(
                            {
                                "detail": "textbook_chapter_id is required for textbook assignments"
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                    try:
                        textbook_chapter = TextbookChapter.objects.get(
                            id=textbook_chapter_id
                        )
                    except TextbookChapter.DoesNotExist:
                        assignment.delete()
                        return Response(
                            {
                                "detail": f"TextbookChapter with id {textbook_chapter_id} does not exist"
                            },
                            status=status.HTTP_404_NOT_FOUND,
                        )

                    reading_contents = ReadingContent.objects.filter(
                        textbook_chapter=textbook_chapter,
                        type="textbook",
                        active=True,
                        textbook_listening=False,
                    ).order_by("sequence_number")

                    if not reading_contents.exists():
                        assignment.delete()
                        return Response(
                            {
                                "detail": "No reading contents available for this chapter"
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                    latest_assignment = (
                        StudentReadingContentMap.objects.filter(
                            student=student,
                            reading_content__textbook_chapter=textbook_chapter,
                            assignment__academic_year=standard.academic_year,
                        )
                        .order_by("-assignment__given_date")
                        .first()
                    )

                    if latest_assignment:
                        last_sequence_number = (
                            latest_assignment.reading_content.sequence_number
                        )
                        next_reading_contents = reading_contents.filter(
                            sequence_number__gt=last_sequence_number
                        )
                        if not next_reading_contents.exists():
                            assignment.delete()
                            return Response(
                                {
                                    "detail": "Student has already completed all content for this chapter"
                                },
                                status=status.HTTP_400_BAD_REQUEST,
                            )
                        reading_content = next_reading_contents.first()
                    else:
                        reading_content = reading_contents.first()

                    assignment.reading_contents.add(reading_content)
                    StudentReadingContentMap.objects.create(
                        student=student,
                        assignment=assignment,
                        reading_content=reading_content,
                    )
                    assign_quiz(student, assignment, reading_content)

            # --- Final Success Response ---
            assignment.refresh_from_db()
            assigned_ids = list(
                assignment.reading_contents.values_list("id", flat=True)
            )

            if not assigned_ids:
                # This case might happen if automatic selection finds no content
                assignment.delete()
                return Response(
                    {"detail": "No suitable content was found to assign."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            return Response(
                {
                    "detail": "Assignment created successfully",
                    "assignment_id": assignment.id,
                    "reading_contents": assigned_ids,
                },
                status=status.HTTP_201_CREATED,
            )

        except Exception as e:
            import logging

            logger = logging.getLogger(__name__)
            logger.error(f"Error in assign_individual: {str(e)}")
            # If an assignment object was created before the error, delete it to prevent orphaned records.
            if "assignment" in locals() and assignment.pk:
                assignment.delete()
            return Response(
                {"detail": f"An error occurred: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


@extend_schema(tags=["SubmmittedRecordings"])
class SubmittedRecordingsViewSet(ModelViewSet):
    queryset = SubmittedRecordings.objects.all().order_by("-created")
    serializer_class = SubmittedRecordingsSerializer
    parser_classes = [MultiPartParser]

    def create(self, request, *args, **kwargs) -> Response:
        request_data = OrderedDict()
        request_data.update(request.data)
        student_id = request.data.get("student_id") or request.user.student.id
        # handle audio_duration (if sent from frontend)
        audio_duration = request.data.get("audio_duration")
        if audio_duration:
            request_data["audio_duration"] = audio_duration

        listened_to_expert = request.data.get("listened_to_expert") in ["true", True]
        request_data.update(student=student_id)
        final_submission = (
            True if request.data.get("is_submitted") in ["true", True] else False
        )
        submitted_assignments = self.queryset.filter(
            assignment_id=request.data.get("assignment"), student_id=student_id
        )
        if submitted_assignments.filter(is_submitted=True).exists():
            return Response(
                {
                    "detail": "You have already submitted an assignment",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        elif final_submission:
            submitted_assignment = self.queryset.filter(
                assignment_id=request.data.get("assignment"),
                student_id=student_id,
            ).first()
            
            # Check if submission exists before accessing attributes
            if submitted_assignment is None:
                return Response(
                    {
                        "detail": "No recording found to submit. Please ensure you have recorded at least once.",
                        "error": "No submission to finalize",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            submitted_assignment.is_submitted = final_submission
            if listened_to_expert:
                submitted_assignment.listened_to_expert = True
            if audio_duration:
                submitted_assignment.audio_duration = audio_duration
            submitted_assignment.save()
            submitted_assignment_id = submitted_assignment.id
            submitted_assignment = self.get_serializer(submitted_assignment).data
            submitted_assignment.update(
                total_attempt_counts=submitted_assignments.count(),
                previous_attempts=self.get_serializer(
                    submitted_assignments.exclude(id=submitted_assignment_id), many=True
                ).data,
            )
            return Response(
                {
                    "detail": "Recording Submitted Successfully.",
                    "submitted_assignment": submitted_assignment,
                },
                status=status.HTTP_200_OK,
            )
        elif submitted_assignments.filter(is_submitted=False).count() == 5:
            return Response(
                {
                    "detail": "Attempt can not be submitted as you did 5 attempts already. "
                    "Please do final submission",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = self.get_serializer(data=request_data)
        if listened_to_expert:
            request_data["listened_to_expert"] = True

        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers = self.get_success_headers(serializer.data)
        submitted_assignment = serializer.data
        submitted_assignment.update(
            total_attempt_counts=submitted_assignments.count(),
            previous_attempts=self.get_serializer(
                submitted_assignments.exclude(id=serializer.data["id"]), many=True
            ).data,
        )
        return Response(
            {
                "detail": "Recording Submitted Successfully.",
                "submitted_assignment": submitted_assignment,
            },
            status=status.HTTP_201_CREATED,
            headers=headers,
        )

    def perform_create(self, serializer):
        submitted_assignment = serializer.save()
        azure_response = self.request.data.get("azure_response")
        azure_response = json.loads(azure_response)
        misspelled_word_indexes = get_mistake_word_indexes(
            azure_response.get("DisplayText"),
            submitted_assignment.reading_content.content,
        )
        misspelled_words = ReadingContentWordsMapping.objects.filter(
            reading_content_id=self.request.data.get("reading_content"),
            index__in=misspelled_word_indexes,
        )
        submitted_assignment.misspelled_words.add(*misspelled_words)
        total_words = submitted_assignment.reading_content.words.count()
        correct_words = total_words - submitted_assignment.misspelled_words.count()
        submitted_assignment.score = round((correct_words / total_words) * 100, 2)
        submitted_assignment.stt_response = azure_response
        submitted_assignment.save()

    def retrieve(self, request, *args, **kwargs):
        assignment_code = request.query_params.get("assignment_id")
        student_id = request.query_params.get("student_id") or request.user.student.id
        if assignment_code and student_id:
            submitted_assignment = self.queryset.filter(
                assignment__code=assignment_code,
                student_id=student_id,
                is_submitted=True,
            ).last()
            if submitted_assignment:
                submitted_assignments = (
                    self.queryset.filter(
                        assignment__code=assignment_code,
                        student_id=student_id,
                    )
                    .annotate(misspelled_words_counts=Count("misspelled_words"))
                    .order_by("created")
                )
                serializer = self.get_serializer(submitted_assignment).data
                serializer.update(
                    total_attempt_counts=submitted_assignments.count(),
                    previous_attempts=self.get_serializer(
                        submitted_assignments.exclude(id=submitted_assignment.id),
                        many=True,
                    ).data,
                    score_summary=submitted_assignments.values_list("score", flat=True),
                )
                return Response(serializer)
            return Response({"detail": "No assignment submitted yet."})
        return Response(
            {"detail": "Please provide assignment id and student id."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    @action(
        ["GET"],
        detail=False,
        url_path="recording-attempts",
        url_name="recording_attempts",
    )
    def recording_attempts(self, request, *args, **kwargs):
        assignment_id = request.query_params.get("assignment_id")
        student_id = request.query_params.get("student_id") or request.user.student.id
        if assignment_id and student_id:
            recording_attempts = self.queryset.filter(
                assignment__id=assignment_id,
                student_id=student_id,
            )
            if recording_attempts.exists():
                serializer = self.get_serializer(recording_attempts, many=True).data
                return Response(serializer)
            return Response({"detail": "No recording attempts available."})
        return Response(
            {"detail": "Please provide assignment id and student id."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    @action(
        ["POST"],
        detail=False,
        url_path="cancel-submissions",
        url_name="cancel_submissions",
    )
    def cancel_submissions(self, request, *args, **kwargs):
        student_id = request.data.get("student_id") or request.user.student.id
        if request.data.get("assignment_id"):
            submitted_assignments = self.queryset.filter(
                assignment__code=request.data.get("assignment_id"),
                student_id=student_id,
            )
            if not submitted_assignments.filter(is_submitted=True).exists():
                submitted_assignments.delete()
                return Response(
                    {"detail": "Attempts cancelled Successfully"},
                    status=status.HTTP_200_OK,
                )
            return Response(
                {"detail": "Submitted assignment can not be deleted"},
                status=status.HTTP_200_OK,
            )
        return Response(
            {"detail": "Please provide assignment_id"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    @action(["POST"], detail=True, url_path="submit-review", url_name="submit_review")
    def submit_review(self, request, *args, **kwargs):
        if request.data.get("review"):
            submitted_assignment = self.get_object()
            submitted_assignment.review = request.data.get("review")
            submitted_assignment.review_given_date = timezone.localtime()
            submitted_assignment.save()
            serializer = self.get_serializer(submitted_assignment)
            headers = self.get_success_headers(serializer.data)
            return Response(
                data={"data": serializer.data, "detail": "Review added successfully."},
                status=status.HTTP_201_CREATED,
                headers=headers,
            )
        return Response(
            {"detail": "Please provide review."}, status=status.HTTP_400_BAD_REQUEST
        )

    @action(
        ["GET"],
        detail=False,
        url_path="submitted-reviews",
        url_name="submitted_reviews",
    )
    def submitted_reviews(self, request, *args, **kwargs):
        submitted_assignments = (
            self.queryset.filter(
                review__isnull=False, student=request.user.student, is_submitted=True
            )
            .exclude(review="")
            .select_related("assignment", "reading_content")
            .order_by("-modified")
        )
        serializer = SubmittedRecordingsReviewSerializer(
            submitted_assignments, many=True
        )
        return Response(data=serializer.data)


@extend_schema(tags=["SubmitQuizResponse"])
@method_decorator(csrf_exempt, name="dispatch")
class SubmitQuizResponsesView(APIView):
    permission_classes = [IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    def post(self, request, assignment_id):
        # Get all quiz mappings for this student and assignment
        student_quiz_maps = StudentQuizMap.objects.filter(
            student=request.user.student, assignment_id=assignment_id
        )

        if not student_quiz_maps.exists():
            return Response(
                {"detail": "No quiz mappings found for this student and assignment."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not isinstance(request.data, list):
            return Response(
                {"detail": "Request data must be a list of question responses."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Extract all question and option IDs from the request
        question_ids = [
            item.get("question") for item in request.data if item.get("question")
        ]
        option_ids = [
            item.get("selected_option")
            for item in request.data
            if item.get("selected_option")
        ]

        # Fetch all questions and options in bulk
        questions = {q.id: q for q in QuizQuestion.objects.filter(id__in=question_ids)}
        options = {
            opt.id: opt for opt in QuizQuestionOption.objects.filter(id__in=option_ids)
        }

        # Create a mapping of question to student_quiz_map
        question_to_quiz_map = {sqm.quiz_question_id: sqm for sqm in student_quiz_maps}

        responses = []
        errors = []

        for item in request.data:
            question_id = item.get("question")
            selected_option_id = item.get("selected_option")
            response_time = item.get("response_time")

            if not question_id or not selected_option_id:
                errors.append(
                    {
                        "detail": "Missing 'question' or 'selected_option' in request data.",
                        "data": item,
                    }
                )
                continue

            question = questions.get(question_id)
            selected_option = options.get(selected_option_id)
            student_quiz_map = question_to_quiz_map.get(question_id)

            if not all([question, selected_option, student_quiz_map]):
                errors.append(
                    {
                        "detail": (
                            f"Invalid question ({question_id}), option ({selected_option_id}), "
                            "or question not associated with this assignment."
                        ),
                        "data": item,
                    }
                )
                continue

            if selected_option.question_id != question.id:
                errors.append(
                    {
                        "detail": f"Option {selected_option_id} does not belong to question {question_id}.",
                        "data": item,
                    }
                )
                continue

            # Create or update the response
            response_obj, created = StudentQuizResponse.objects.update_or_create(
                student_quiz=student_quiz_map,
                question=question,
                defaults={
                    "selected_option": selected_option,
                    "is_correct": selected_option.is_correct,
                    "response_time": response_time,
                },
            )

            responses.append(
                {
                    "question": question.id,
                    "selected_option": selected_option.id,
                    "is_correct": selected_option.is_correct,
                    "response_time": str(response_obj.response_time)
                    if response_obj.response_time
                    else None,
                    "student_quiz_map": student_quiz_map.id,
                }
            )

        # # Update completion status for quiz maps
        self._update_quiz_completion_status(student_quiz_maps)

        response_status = (
            status.HTTP_200_OK if responses else status.HTTP_400_BAD_REQUEST
        )
        return Response(
            {
                "responses": responses,
                "errors": errors,
                "quiz_maps": [
                    {
                        "id": sqm.id,
                        "completed": sqm.completed,
                        "completed_at": sqm.completed_at,
                        "score": sqm.score,
                    }
                    for sqm in student_quiz_maps
                ],
            },
            status=response_status,
        )

    def _update_quiz_completion_status(self, student_quiz_maps):
        for quiz_map in student_quiz_maps:
            # Get total responses for this quiz map
            total_responses = StudentQuizResponse.objects.filter(
                student_quiz=quiz_map
            ).count()

            # Get total questions for this quiz
            total_questions = QuizQuestion.objects.filter(
                id=quiz_map.quiz_question_id
            ).count()

            # If all questions are answered
            if total_responses == total_questions:
                # Calculate score based on correct answers
                correct_answers = StudentQuizResponse.objects.filter(
                    student_quiz=quiz_map, is_correct=True
                ).count()

                score = correct_answers

                # Update the quiz map
                quiz_map.score = score
                quiz_map.completed = True
                quiz_map.completed_at = timezone.now()
                quiz_map.save()


@extend_schema(tags=["RetriveQuizResponse"])
@method_decorator(csrf_exempt, name="dispatch")
class RetrieveQuizView(APIView):
    permission_classes = [IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    def get(self, request, reading_content_id):
        reading_content = get_object_or_404(ReadingContent, pk=reading_content_id)
        questions = QuizQuestion.objects.filter(reading_content=reading_content)

        quiz_data = {
            "id": reading_content.id,
            "title": reading_content.title,
            "content": reading_content.content,
            "questions": [],
        }

        for question in questions:
            options = QuizQuestionOption.objects.filter(question=question)
            question_data = {
                "id": question.id,
                "text": question.text,
                "options": [
                    {
                        "id": option.id,
                        "text": option.text,
                        "is_correct": option.is_correct,
                    }
                    for option in options
                ],
            }
            quiz_data["questions"].append(question_data)

        return Response(quiz_data, status=status.HTTP_200_OK)


@extend_schema(tags=["Assignments"])
def teacher_submission_summary(request):
    today = timezone.now().date()
    start_of_month = today.replace(day=1)

    summary_data = []
    initial_data = {"start_date": start_of_month, "end_date": today}

    form = TeacherTimeFrameForm(request.GET or None, initial=initial_data)

    sort_field = request.GET.get("sort", "actual_class")
    sort_direction = request.GET.get("direction", "asc")
    download = request.GET.get("download")
    pending_count_filter = request.GET.get("pending_count")
    total_students = 0

    if form.is_valid():
        username = form.cleaned_data["teacher_username"]
        start_date = form.cleaned_data["start_date"]
        end_date = form.cleaned_data["end_date"]
        paused_status = form.cleaned_data["paused_status"]
        actual_class = form.cleaned_data["actual_class"]  # Get the actual class filter
        all_submitted = form.cleaned_data[
            "all_submitted"
        ]  # Get the all submitted checkbox value
        end_date_inclusive = end_date + timedelta(days=1)

        try:
            teacher = Teacher.objects.get(user__username=username)
        except Teacher.DoesNotExist:
            form.add_error("teacher_username", "No teacher found with this username")
            return render(request, "admin/teacher_summary.html", {"form": form})

        valid_students = Student.objects.filter(
            school=teacher.school, section__teachers=teacher
        ).distinct()

        assignments = Assignment.objects.filter(
            teacher=teacher, given_date__range=(start_date, end_date_inclusive)
        )

        student_ids_with_assignments = assignments.values_list(
            "students", flat=True
        ).distinct()

        # Final list of students: must belong to section+school and have assignments
        students_query = valid_students.filter(id__in=student_ids_with_assignments)

        # Filter students by paused status if specified
        students_query = Student.objects.filter(id__in=student_ids_with_assignments)

        if paused_status == "paused":
            students_query = students_query.filter(is_paused=True)
        elif paused_status == "unpaused":
            students_query = students_query.filter(is_paused=False)

        # Filter students by actual class if specified
        if actual_class:
            students_query = students_query.filter(standard__name=actual_class)

        students = students_query.all()

        for student in students:
            student_assignments = assignments.filter(students=student)
            assigned_count = student_assignments.count()

            textbook_count = student_assignments.filter(type="textbook").count()
            passage_count = student_assignments.filter(type="passage").count()

            # Get all recordings for this student from their assignments
            all_recordings = SubmittedRecordings.objects.filter(
                assignment__in=student_assignments, student_id=student.id
            )

            # Filter for submitted recordings only
            submitted_recordings = all_recordings.filter(is_submitted=True)
            submitted_count = submitted_recordings.count()

            # Calculate pending assignments (assignments that haven't been submitted)
            pending_count = max(0, assigned_count - submitted_count)

            # Calculate if this student has submitted all assignments
            all_assignments_submitted = (
                assigned_count > 0 and submitted_count >= assigned_count
            )

            if pending_count_filter is not None and pending_count_filter.isdigit():
                if pending_count != int(pending_count_filter):
                    continue
            # Skip if we're filtering for all-submitted and this student hasn't submitted all
            if all_submitted and not all_assignments_submitted:
                continue

            assignment_averages = []
            best_scores = []

            for assignment in student_assignments:
                submitted_recordings = SubmittedRecordings.objects.filter(
                    assignment=assignment, student_id=student.id
                )

                valid_scores = [
                    rec.score for rec in submitted_recordings if rec.score is not None
                ]

                if valid_scores:
                    assignment_avg = sum(valid_scores) / len(valid_scores)
                    assignment_averages.append(assignment_avg)

                best_score = submitted_recordings.order_by("-score").first()
                if best_score is not None and best_score.score is not None:
                    best_scores.append(best_score.score)

            if assignment_averages:
                all_attempts_avg = sum(assignment_averages) / len(assignment_averages)
            else:
                all_attempts_avg = 0

            if best_scores:
                best_scores_list = [score for score in best_scores if score is not None]
                best_scores_avg = (
                    sum(best_scores_list) / len(best_scores_list)
                    if best_scores_list
                    else 0
                )
            else:
                best_scores_avg = 0

            # Calculate average of only the latest submitted attempt scores
            latest_attempts = {}
            for assignment in student_assignments:
                # Get the latest submitted recording for each assignment
                latest_submitted = (
                    all_recordings.filter(
                        assignment_id=assignment.id, is_submitted=True
                    )
                    .order_by("-created")
                    .first()
                )

                if latest_submitted:
                    latest_attempts[assignment.id] = latest_submitted

            latest_attempts_scores = [
                recording.score
                for recording in latest_attempts.values()
                if recording.score is not None
            ]
            latest_attempts_avg = (
                sum(latest_attempts_scores) / len(latest_attempts_scores)
                if latest_attempts_scores
                else 0
            )
            all_except_last_scores = []
            for assignment in student_assignments:
                submitted = all_recordings.filter(
                    assignment_id=assignment.id, is_submitted=True
                ).order_by("-created")

                # Default to 0, will be updated only if conditions are met
                avg_except_last = 0

                if submitted.count() > 1:
                    # Get scores from all attempts except the most recent one
                    remaining_scores = [
                        rec.score for rec in submitted[1:] if rec.score is not None
                    ]
                    if remaining_scores:
                        # Calculate the average only if there are scores to average
                        avg_except_last = sum(remaining_scores) / len(remaining_scores)

                # Append the calculated average (or the default 0) for every assignment
                all_except_last_scores.append(avg_except_last)

            if all_except_last_scores:
                all_except_last_attempt_avg = sum(all_except_last_scores) / len(
                    all_except_last_scores
                )
            else:
                all_except_last_attempt_avg = 0

            mapping_count = StudentReadingContentMap.objects.filter(
                assignment__in=student_assignments, student_id=student.id
            ).count()

            summary_data.append(
                {
                    "username": student.user.username,
                    "student_name": student.user.name,  # Added student name
                    "actual_class": str(student.standard),
                    "assigned": assigned_count,
                    "submitted": submitted_count,
                    "pending": pending_count,  # Added pending count
                    "textbook": textbook_count,
                    "passage": passage_count,
                    "all_attempts_avg": round(all_attempts_avg, 2),
                    "latest_attempt_avg": round(latest_attempts_avg, 2),
                    "best_scores_avg": round(best_scores_avg, 2),
                    "all_except_last_attempt_avg": round(
                        all_except_last_attempt_avg, 2
                    ),
                    "all_submitted": all_assignments_submitted,  # Add flag for displaying
                }
            )

        total_students = len(summary_data)

        # Move sorting outside the student loop
        if summary_data and sort_field in summary_data[0]:
            reverse_sort = sort_direction == "desc"

            if sort_field == "actual_class":
                summary_data = sorted(
                    summary_data,
                    key=lambda x: str(x[sort_field]) if x[sort_field] else "",
                    reverse=reverse_sort,
                )
            else:
                summary_data = sorted(
                    summary_data, key=lambda x: x[sort_field], reverse=reverse_sort
                )

    if "download" in request.GET and request.GET["download"] == "excel":
        # Get the teacher's name and date range from the form
        teacher_name = form.cleaned_data["teacher_username"]
        start_date = form.cleaned_data["start_date"]
        end_date = form.cleaned_data["end_date"]

        # Create the filename: teachername_startdate_enddate.xlsx
        filename = f"{teacher_name}_{start_date.strftime('%Y-%m-%d')}_{end_date.strftime('%Y-%m-%d')}.xlsx"

        # Create a response object and set the content type for Excel files
        response = HttpResponse(
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'

        # Create the Excel workbook and add a worksheet
        workbook = xlsxwriter.Workbook(response)
        worksheet = workbook.add_worksheet()

        # Write the header row to the Excel sheet
        headers = [
            "Username",
            "Student Name",
            "Actual Class",
            "Assigned",
            "Submitted",
            "Pending",
            "Textbook",
            "Passage",
            "All Attempts Avg",
            "Latest Attempt Avg",
            "Best Score Attempt Avg",
            "All except last attempt avg",
            "All Submitted",
        ]
        worksheet.write_row(0, 0, headers)

        # Write data rows
        row = 1
        for item in summary_data:
            worksheet.write_row(
                row,
                0,
                [
                    item["username"],
                    item["student_name"],
                    item["actual_class"],
                    item["assigned"],
                    item["submitted"],
                    item["pending"],
                    item["textbook"],
                    item["passage"],
                    item["all_attempts_avg"],
                    item["latest_attempt_avg"],
                    item["best_scores_avg"],
                    item["all_except_last_attempt_avg"],
                    "Yes" if item.get("all_submitted", False) else "No",
                ],
            )
            row += 1

        # Close the workbook to write the data to the response
        workbook.close()

        # Return the response, which will prompt the user to download the file
        return response

    next_direction = "asc" if sort_direction == "desc" else "desc"

    return render(
        request,
        "admin/teacher_summary.html",
        {
            "form": form,
            "summary_data": summary_data,
            "total_users": total_students,
            "title": "Teacher Submission Summary",
            "current_sort": sort_field,
            "current_direction": sort_direction,
            "next_direction": next_direction,
        },
    )


@extend_schema(tags=["Assignments"])
def student_assignment_summary(request):
    today = timezone.now().date()
    start_of_month = today.replace(day=1)

    assignment_data = []
    initial_data = {"start_date": start_of_month, "end_date": today}

    form = StudentTimeFrameForm(request.GET or None, initial=initial_data)

    sort_field = request.GET.get("sort", "given_date")
    sort_direction = request.GET.get("direction", "asc")
    download = request.GET.get("download")
    total_assignments = 0

    if form.is_valid():
        username = form.cleaned_data["student_username"]
        start_date = form.cleaned_data["start_date"]
        end_date = form.cleaned_data["end_date"]
        assignment_type = form.cleaned_data["assignment_type"]
        is_submitted = form.cleaned_data["is_submitted"]
        end_date_inclusive = end_date + timedelta(days=1)

        try:
            student = Student.objects.get(user__username=username)
        except Student.DoesNotExist:
            form.add_error("student_username", "No student found with this username")
            return render(request, "admin/student_summary.html", {"form": form})

        # Get assignments for this student within the date range
        assignments_query = Assignment.objects.filter(
            students=student, given_date__range=(start_date, end_date_inclusive)
        )

        # Filter by assignment type if specified
        if assignment_type:
            assignments_query = assignments_query.filter(type=assignment_type)

        assignments = assignments_query.all()

        for assignment in assignments:
            # Get all recordings for this assignment by this student
            recordings = SubmittedRecordings.objects.filter(
                assignment=assignment, student_id=student.id
            )

            # Check if there are submitted recordings
            has_submitted = recordings.filter(is_submitted=True).exists()

            # Skip if we're filtering for submitted/not submitted
            if is_submitted == "submitted" and not has_submitted:
                continue
            elif is_submitted == "not_submitted" and has_submitted:
                continue

            # Get the latest recording (submitted or not)
            latest_recording = recordings.order_by("-created").first()

            # Get the latest submitted recording
            latest_submitted = (
                recordings.filter(is_submitted=True).order_by("-created").first()
            )

            # Calculate best score from all submissions
            best_score_record = (
                recordings.filter(is_submitted=True).order_by("-score").first()
            )
            best_score = best_score_record.score if best_score_record else None

            # Get average score of all submitted recordings
            submitted_scores = [
                rec.score
                for rec in recordings.filter(is_submitted=True)
                if rec.score is not None
            ]
            avg_score = (
                sum(submitted_scores) / len(submitted_scores)
                if submitted_scores
                else None
            )

            avg_score_excl = recordings.filter(is_submitted=False)
            avg_score_excl_last_false = [
                rec.score for rec in avg_score_excl if rec.score is not None
            ]
            avg_score_excl_last = (
                sum(avg_score_excl_last_false) / len(avg_score_excl_last_false)
                if avg_score_excl_last_false
                else None
            )

            # Calculate attempts count
            total_attempts = recordings.count()
            submitted_attempts = recordings.filter(is_submitted=True).count()

            # Get the reading content mapping if it exists
            content_mapping = StudentReadingContentMap.objects.filter(
                assignment=assignment, student_id=student.id
            ).first()

            assignment_data.append(
                {
                    "assignment_id": assignment.id,
                    "given_date": assignment.given_date,
                    "type": assignment.type,
                    "title": content_mapping.reading_content.title or "N/A",
                    "teacher": assignment.teacher.user.name,
                    "total_attempts": total_attempts,
                    "submitted_attempts": submitted_attempts,
                    "best_score": round(best_score, 2)
                    if best_score is not None
                    else None,
                    "avg_score": round(avg_score, 2) if avg_score is not None else None,
                    "all_score_except_last_avg": round(avg_score_excl_last, 2)
                    if avg_score_excl_last is not None
                    else None,
                    "latest_score": round(latest_submitted.score, 2)
                    if latest_submitted and latest_submitted.score is not None
                    else None,
                    "status": "Submitted" if has_submitted else "Not Submitted",
                    "last_attempt": latest_recording.created
                    if latest_recording
                    else None,
                }
            )

        total_assignments = len(assignment_data)

        # Sort the data based on user's preference
        if assignment_data and sort_field in assignment_data[0]:
            reverse_sort = sort_direction == "desc"

            if sort_field in ["given_date", "last_attempt"]:
                assignment_data = sorted(
                    assignment_data,
                    key=lambda x: x[sort_field]
                    if x[sort_field]
                    else timezone.make_aware(datetime.min),
                    reverse=reverse_sort,
                )
            elif sort_field in ["type", "title", "teacher", "status"]:
                assignment_data = sorted(
                    assignment_data,
                    key=lambda x: str(x[sort_field]) if x[sort_field] else "",
                    reverse=reverse_sort,
                )
            else:
                assignment_data = sorted(
                    assignment_data,
                    key=lambda x: x[sort_field] if x[sort_field] is not None else -1,
                    reverse=reverse_sort,
                )

    if "download" in request.GET and request.GET["download"] == "excel":
        # Get the student's name and date range from the form
        student_name = form.cleaned_data["student_username"]
        start_date = form.cleaned_data["start_date"]
        end_date = form.cleaned_data["end_date"]

        # Create the filename: studentname_startdate_enddate.xlsx
        filename = f"{student_name}_{start_date.strftime('%Y-%m-%d')}_{end_date.strftime('%Y-%m-%d')}.xlsx"

        # Create a response object and set the content type for Excel files
        response = HttpResponse(
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'

        # Create the Excel workbook and add a worksheet
        workbook = xlsxwriter.Workbook(response)
        worksheet = workbook.add_worksheet()

        # Write the header row to the Excel sheet
        headers = [
            "Assignment ID",
            "Given Date",
            "Due Date",
            "Type",
            "Title",
            "Teacher",
            "Total Attempts",
            "Submitted Attempts",
            "Best Score",
            "Average Score",
            "Latest Score",
            "Status",
            "Last Attempt",
        ]
        worksheet.write_row(0, 0, headers)

        # Format date cells
        date_format = workbook.add_format({"num_format": "yyyy-mm-dd"})

        # Write data rows
        row = 1
        for item in assignment_data:
            # Format dates properly for Excel
            given_date = item["given_date"]
            last_attempt = item["last_attempt"]

            worksheet.write(row, 0, item["assignment_id"])
            worksheet.write_datetime(
                row, 1, given_date, date_format
            ) if given_date else worksheet.write(row, 1, "")
            worksheet.write(row, 3, item["type"])
            worksheet.write(row, 4, item["title"])
            worksheet.write(row, 5, item["teacher"])
            worksheet.write(row, 6, item["total_attempts"])
            worksheet.write(row, 7, item["submitted_attempts"])
            worksheet.write(
                row, 8, item["best_score"] if item["best_score"] is not None else ""
            )
            worksheet.write(
                row, 9, item["avg_score"] if item["avg_score"] is not None else ""
            )
            worksheet.write(
                row,
                10,
                item["latest_score"] if item["latest_score"] is not None else "",
            )
            worksheet.write(row, 11, item["status"])
            worksheet.write_datetime(
                row, 12, last_attempt, date_format
            ) if last_attempt else worksheet.write(row, 12, "")

            row += 1

        # Close the workbook to write the data to the response
        workbook.close()

        # Return the response, which will prompt the user to download the file
        return response

    next_direction = "asc" if sort_direction == "desc" else "desc"

    return render(
        request,
        "admin/student_summary.html",
        {
            "form": form,
            "assignment_data": assignment_data,
            "total_assignments": total_assignments,
            "title": "Student Assignment Summary",
            "current_sort": sort_field,
            "current_direction": sort_direction,
            "next_direction": next_direction,
            "student_name": getattr(student, "user", {}).name
            if form.is_valid() and "student" in locals()
            else "",
        },
    )

@extend_schema(tags=["Reading Content Translations"])
class ReadingContentTranslationsView(APIView):
    """
    API endpoint to retrieve translations for a reading content.
    GET /api/reading-content/{id}/translations/

    """
    permission_classes = [AllowAny]

    def get(self, request, reading_content_id):
        """Get translations for a specific reading content."""
        reading_content = get_object_or_404(ReadingContent, pk=reading_content_id)
        
        from praccel.assignment.api.serializers import ReadingContentTranslationsSerializer
        serializer = ReadingContentTranslationsSerializer(reading_content)
        
        return Response(serializer.data, status=status.HTTP_200_OK)