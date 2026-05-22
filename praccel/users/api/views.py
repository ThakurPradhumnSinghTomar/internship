# praccel/users/api/views.py
from collections import defaultdict
from datetime import datetime

from rest_framework.pagination import PageNumberPagination
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Avg, Count, F, OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Coalesce, Concat
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView
from rest_framework.mixins import ListModelMixin, RetrieveModelMixin, UpdateModelMixin
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet, ModelViewSet, ReadOnlyModelViewSet
from rest_framework_simplejwt.settings import timedelta

from praccel.assignment.models import (
    Assignment,
    ReadingContent,
    ReadingContentWordsMapping,
    StudentReadingContentMap,
    SubmittedRecordings,
)
from praccel.classroom.models import SessionStudentSubmissionMap
from praccel.school.api.serializers import SectionSerializer
from praccel.school.models import (
    Section,
    SectionTextbookPreference,
    StudentTextbookPreference,
    Textbook,
    TextbookChapter,
)
from praccel.users.models import (
    PreloadedProfileImage,
    Student,
    Subscription,
    Teacher,
    TeacherCreditWallet,
    UserPreferences,
    UserSubscription,
)

from .serializers import (
    PreloadedProfileImageSerializer,
    PreloadedProfileImageAdminSerializer,
    StudentSerializer,
    SubscriptionSerializer,
    TeacherCreditSerializer,
    TeacherSerializer,
    UserListSerializer,
    UserPreferencesSerializer,
    UserSerializer,
    UserSubscriptionSerializer,
)

User = get_user_model()


@extend_schema(tags=["Users"])
class UserViewSet(RetrieveModelMixin, ListModelMixin, UpdateModelMixin, GenericViewSet):
    serializer_class = UserSerializer
    queryset = User.objects.all()
    lookup_field = "username"

    def get_queryset(self, *args, **kwargs):
        assert isinstance(self.request.user.id, int)
        return self.queryset.filter(id=self.request.user.id)

    @action(detail=False, permission_classes=[IsAuthenticated])
    def me(self, request):
        serializer = UserSerializer(request.user, context={"request": request})
        return Response(status=status.HTTP_200_OK, data=serializer.data)

    @action(methods=["post"], detail=False, url_path="add-or-update-app-version", permission_classes=[IsAuthenticated])
    def add_or_update_app_version(self, request, *args, **kwargs):
        app_version = request.data.get("app_version")
        if app_version:
            request.user.app_version = app_version
            request.user.save()
            return Response(
                data={"detail": "App version added successfully"},
                status=status.HTTP_200_OK,
            )
        return Response(
            data={
                "detail": "app_version is required",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated], url_path="available-profile-images")
    def available_profile_images(self, request):
        """
        Get all active preloaded profile images that users can select.
        """
        images = PreloadedProfileImage.objects.filter(
            is_active=True
        ).order_by("sequence_order")
        serializer = PreloadedProfileImageSerializer(images, many=True)
        return Response(
            {"profile_images": serializer.data},
            status=status.HTTP_200_OK,
        )

    @action(methods=["post"], detail=False, url_path="set-profile-image", permission_classes=[IsAuthenticated])
    def set_profile_image(self, request, *args, **kwargs):
        """
        Set/update the user's profile image from available preloaded images.
        
        Request body:
        {
            "profile_image_id": <int>
        }
        """
        profile_image_id = request.data.get("profile_image_id")
        
        if not profile_image_id:
            return Response(
                {"detail": "profile_image_id is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            profile_image = PreloadedProfileImage.objects.get(
                id=profile_image_id,
                is_active=True
            )
        except PreloadedProfileImage.DoesNotExist:
            return Response(
                {"detail": "Profile image not found or is inactive"},
                status=status.HTTP_404_NOT_FOUND,
            )
        
        # Update user's profile image
        request.user.profile_image = profile_image
        request.user.save()
        
        # Return updated user data
        serializer = UserSerializer(request.user, context={"request": request})
        return Response(
            {
                "detail": "Profile image updated successfully",
                "user": serializer.data
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(tags=["Students"])
class StudentViewSet(ModelViewSet):
    serializer_class = StudentSerializer
    queryset = Student.objects.all()

    @action(methods=["get"], detail=False)
    def dashboard(self, request, *args, **kwargs):
        user = request.user

        # 1️⃣ user has no student profile
        if not hasattr(user, "student"):
            return Response(
                {
                    "detail": "User is not associated with a student profile."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        student = user.student
        if not student.section:
            return Response(
                {
                    "detail": "Student is not assigned to any section.",
                    "section": None,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            data={
                "new_assignments": request.user.student.assignment_wise_reading_contents.filter(
                    saw=False
                ).count(),
                "new_feedbacks": request.user.student.students_submitted_recordings.filter(
                    is_submitted=True, review__isnull=False, read_review=False
                ).count(),
                "show_feedback": request.user.student.show_feedback,
                "audio_auto_play": request.user.student.audio_auto_play,
                "app_version": request.user.app_version,
                "textbook_model_reading": request.user.textbook_model_reading,
                "section": Section.objects.filter(
                    id=request.user.student.section.id
                ).values(
                    "id", "standard__name", "name", "textbook__id", "textbook__name"
                ),
                "student_textbook_preferences": list(
                    request.user.student.student_textbook_preferences.values(
                        "textbook__id", "textbook__name", "section", "student_default"
                    )
                ),
            },
            status=status.HTTP_200_OK,
        )

    @action(methods=["post"], detail=False, url_path="read-assignment")
    def read_assignment(self, request, *args, **kwargs):
        student_reading_contents = (
            request.user.student.assignment_wise_reading_contents.filter(saw=False)
        )
        student_reading_contents.update(saw=True)
        return Response(data={"detail": "Read Successfully"}, status=status.HTTP_200_OK)

    @action(methods=["post"], detail=False, url_path="read-feedback")
    def read_feedback(self, request, *args, **kwargs):
        student_feedbacks = request.user.student.students_submitted_recordings.filter(
            is_submitted=True, review__isnull=False, read_review=False
        )
        student_feedbacks.update(read_review=True)
        return Response(data={"detail": "Read Successfully"}, status=status.HTTP_200_OK)

    @action(methods=["post"], detail=False, url_path="update-student-config")
    def update_student_config(self, request, *args, **kwargs):
        student = request.user.student
        student.audio_auto_play = (
            True if request.data.get("audio_auto_play") == "true" else False
        )
        student.save()
        return Response(
            data={"detail": "Settings updated successfully"}, status=status.HTTP_200_OK
        )

    @action(methods=["post"], detail=False, url_path="update-preferences")
    def update_preference(self, request, *args, **kwargs):
        textbook_id = request.data.get("textbook_id")
        section_id = request.data.get("section_id")
        student_default = request.data.get("student_default")
        student = request.user.student
        if not textbook_id or not section_id:
            return Response(
                data={"detail": "textbook_id and section_id are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            textbook = Textbook.objects.get(id=textbook_id)
            section = Section.objects.get(id=section_id)

            existing_pref = StudentTextbookPreference.objects.filter(
                student=student, textbook=textbook, section=section
            ).first()

            if existing_pref:
                existing_pref.student_default = student_default
                existing_pref.save()
                StudentTextbookPreference.objects.filter(student=student).exclude(
                    id=existing_pref.id
                ).delete()

            else:
                StudentTextbookPreference.objects.filter(student=student).delete()

                StudentTextbookPreference.objects.create(
                    student=student,
                    textbook=textbook,
                    section=section,
                    student_default=student_default,
                )

            return Response(
                data={"detail": "Preference updated successfully"},
                status=status.HTTP_200_OK,
            )

        except Textbook.DoesNotExist:
            return Response(
                {"detail": "Textbook not found"}, status=status.HTTP_404_NOT_FOUND
            )
        except Section.DoesNotExist:
            return Response(
                {"detail": "Section not found"}, status=status.HTTP_404_NOT_FOUND
            )


@extend_schema(tags=["Teachers"])
class TeacherViewSet(ModelViewSet):
    serializer_class = TeacherSerializer
    queryset = Teacher.objects.all()

    @action(methods=["get"], detail=False, url_path="standard-sections")
    def standard_sections(self, request, *args, **kwargs):
        try:
            teacher = Teacher.objects.get(user_id=request.user.id)

            sections = (
                Section.objects.filter(
                    Q(deactivate_date__isnull=True)
                    | Q(deactivate_date__gt=timezone.now()),
                    teachers__user_id=request.user.id,
                )
                .select_related("standard")
                .prefetch_related(
                    "section_students",
                    "textbook",
                    "textbook__chapters",
                    "textbook__chapters__reading_contents",
                    "sectiontextbookpreference_set",
                )
                .annotate(student_count=Count("section_students"))
                .filter(student_count__gt=0)
                .annotate(
                    active_student_count=Count(
                        "section_students", filter=Q(section_students__is_paused=False)
                    )
                )
                .filter(active_student_count__gt=0)
                .order_by("standard__name", "name")
                .distinct()
            )

            data = []
            for section in sections:
                textbooks = section.textbook.all()

                if not textbooks.exists():
                    data.append(
                        {
                            "standard__name": str(section.standard.name),
                            "name": section.name,
                            "section_id": section.id,
                            "textbook_id": None,
                            "textbook_name": None,
                            "chapters": [],
                            "assign_all_passages_of_textbook_chapter": teacher.assign_all_passages_of_textbook_chapter,
                            "number_of_story_passages_for_bulk_assign": teacher.number_of_story_passages_for_bulk_assign,
                            "show_textbook": section.show_textbook,
                        }
                    )
                else:
                    for textbook in textbooks:
                        chapters = textbook.chapters.all().order_by("sequence_number")
                        chapter_data = []

                        preference = section.sectiontextbookpreference_set.filter(
                            textbook=textbook
                        ).first()

                        is_assignment_default = (
                            preference.assignment_default if preference else False
                        )
                        is_classroom_default = (
                            preference.classroom_default if preference else False
                        )

                        for chapter in chapters:
                            reading_contents = chapter.reading_contents.filter(
                                active=True, textbook_listening=False
                            )

                            total_assigned = (
                                Assignment.objects.filter(
                                    reading_contents__in=reading_contents,
                                    section=section,
                                )
                                .distinct()
                                .count()
                            )

                            chapter_data.append(
                                {
                                    "title": chapter.title,
                                    "type": chapter.get_type_display(),
                                    "id": chapter.id,
                                    "sequence_number": chapter.sequence_number,
                                    "total_reading_contents": reading_contents.count(),
                                    "total_assigned_reading_contents": total_assigned,
                                }
                            )

                        data.append(
                            {
                                "standard__name": str(section.standard.name),
                                "name": section.name,
                                "section_id": section.id,
                                "textbook_id": textbook.id,
                                "textbook_name": textbook.name,
                                "chapters": chapter_data,
                                "assign_all_passages_of_textbook_chapter": teacher.assign_all_passages_of_textbook_chapter,
                                "number_of_story_passages_for_bulk_assign": teacher.number_of_story_passages_for_bulk_assign,
                                "show_textbook": section.show_textbook,
                                "assignment_default": is_assignment_default,
                                "classroom_default": is_classroom_default,
                            }
                        )

            return Response(data, status=status.HTTP_200_OK)

        except Teacher.DoesNotExist:
            return Response(
                {"error": "Teacher not found for the current user"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def get_classroom_analytics(self, student, start_date, end_date):
        """Get classroom reading analytics for all sessions within date range"""

        classroom_sessions = SessionStudentSubmissionMap.objects.filter(
            student=student,
            submitted_at__range=[start_date, end_date],
            is_submitted=True,
        ).select_related("reading_content")

        # Calculate average score
        avg_score = (
            classroom_sessions.aggregate(avg_score=Avg("score"))["avg_score"] or 0
        )

        # Get difficult words with optimized query
        difficult_words_data = (
            classroom_sessions.prefetch_related("misspelled_words__word_content")
            .values("misspelled_words__word_content__word")
            .annotate(mistake_count=Count("misspelled_words__word_content__word"))
            .filter(mistake_count__gte=1)
            .order_by("-mistake_count")  # Most difficult words first
        )

        difficult_words = [
            item["misspelled_words__word_content__word"]
            for item in difficult_words_data
            if item["misspelled_words__word_content__word"]
        ]

        return {
            "student_id": student.user.id,
            "student_name": student.user.name,
            "username": student.user.username,
            "standard_name": student.standard.name,
            "section_name": student.section.name,
            "roll_no": student.roll_no,
            "avg_score": round(float(avg_score), 2),
            "difficult_words": ", ".join(difficult_words),
            "no_of_difficult_words": len(difficult_words),
        }

    def get_word_analysis_for_assignments(self, student, assignments):
        """Analyze word improvement and difficulty for assignments"""

        improved_words = set()
        difficult_words = set()

        # Get reading contents with prefetch
        reading_contents = StudentReadingContentMap.objects.filter(
            assignment__in=assignments, student=student
        ).values_list("reading_content_id", flat=True)

        if not reading_contents:
            return {"improved_words": [], "difficult_words": []}

        # Get word mappings with optimized prefetch
        word_mappings = ReadingContentWordsMapping.objects.filter(
            reading_content_id__in=reading_contents
        ).select_related("word_content", "reading_content")

        # Prefetch all recordings at once
        all_recordings = (
            SubmittedRecordings.objects.filter(
                student=student, reading_content__in=reading_contents
            )
            .prefetch_related("misspelled_words")
            .order_by("reading_content", "created")
        )

        # Group recordings by reading content for faster lookup
        recordings_by_content = defaultdict(list)
        for recording in all_recordings:
            recordings_by_content[recording.reading_content_id].append(recording)

        for word_mapping in word_mappings:
            word = word_mapping.word_content.word
            content_recordings = recordings_by_content.get(
                word_mapping.reading_content_id, []
            )

            if len(content_recordings) < 2:
                continue

            first_attempt = content_recordings[0]
            submitted_recordings = [r for r in content_recordings if r.is_submitted]

            if not submitted_recordings:
                continue

            last_submitted = submitted_recordings[-1]

            # Check for mistakes using in-memory data
            first_mistake = any(
                mw.id == word_mapping.id for mw in first_attempt.misspelled_words.all()
            )
            last_mistake = any(
                mw.id == word_mapping.id for mw in last_submitted.misspelled_words.all()
            )

            # Categorize the word
            if first_mistake and not last_mistake:
                improved_words.add(word)
            elif first_mistake and last_mistake:
                difficult_words.add(word)

        return {
            "improved_words": sorted(list(improved_words)),
            "difficult_words": sorted(list(difficult_words)),
        }

    def get_assignment_analytics(self, student, start_date, end_date):
        """Get assignment reading analytics for assignments created within date range"""

        # Get assignments with optimized query
        assignments = Assignment.objects.filter(
            created__date__range=[start_date, end_date],
            student_wise_reading_contents__student=student,
        ).distinct()

        if not assignments.exists():
            return self._empty_assignment_analytics(student)

        # Get reading content IDs
        reading_content_ids = StudentReadingContentMap.objects.filter(
            assignment__in=assignments, student=student
        ).values_list("reading_content_id", flat=True)

        # Get all recordings at once with prefetch
        assignment_recordings = (
            SubmittedRecordings.objects.filter(
                student=student, reading_content__in=reading_content_ids
            )
            .select_related("reading_content")
            .order_by("reading_content", "created")
        )

        # Calculate scores
        first_attempts = []
        last_attempts = []
        all_scores = []

        # Group recordings by reading content
        recordings_by_content = defaultdict(list)
        for recording in assignment_recordings:
            recordings_by_content[recording.reading_content.id].append(recording)
            if recording.score is not None:
                all_scores.append(recording.score)

        for content_id, recordings in recordings_by_content.items():
            if recordings and recordings[0].score is not None:
                first_attempts.append(recordings[0].score)

            submitted_recordings = [
                r for r in recordings if r.is_submitted and r.score is not None
            ]
            if submitted_recordings:
                last_attempts.append(submitted_recordings[-1].score)

        # Calculate averages
        first_attempt_avg = (
            sum(first_attempts) / len(first_attempts) if first_attempts else 0
        )
        last_attempt_avg = (
            sum(last_attempts) / len(last_attempts) if last_attempts else 0
        )
        overall_avg = sum(all_scores) / len(all_scores) if all_scores else 0

        # Get word analysis
        word_analysis = self.get_word_analysis_for_assignments(student, assignments)

        return {
            "student_id": student.user.id,
            "student_name": student.user.name,
            "username": student.user.username,
            "standard_name": student.standard.name,
            "section_name": student.section.name,
            "roll_no": student.roll_no,
            "first_attempt_avg_score": round(first_attempt_avg, 2),
            "last_attempt_avg_score": round(last_attempt_avg, 2),
            "overall_avg_score": round(overall_avg, 2),
            "improved_words": ", ".join(word_analysis["improved_words"]),
            "no_of_improved_words": len(word_analysis["improved_words"]),
            "difficult_words": ", ".join(word_analysis["difficult_words"]),
            "no_of_difficult_words": len(word_analysis["difficult_words"]),
        }

    def _empty_assignment_analytics(self, student):
        """Return empty analytics structure"""
        return {
            "student_id": student.user.id,
            "student_name": student.user.name,
            "standard_name": student.standard.name,
            "section_name": student.section.name,
            "username": student.user.username,
            "roll_no": student.roll_no,
            "first_attempt_avg_score": 0.0,
            "last_attempt_avg_score": 0.0,
            "overall_avg_score": 0.0,
            "improved_words": "",
            "no_of_improved_words": 0,
            "difficult_words": "",
            "no_of_difficult_words": 0,
        }

    def get_analytics_data(self, teacher, start_date, end_date):
        """Get both classroom and assignment analytics with optimized queries"""

        if not start_date or not end_date:
            return {"classroom_analytics": [], "assignment_analytics": []}

        # Get all students with optimized query using select_related
        teacher_sections = Section.objects.filter(
            teachers__user_id=teacher.user.id, school_branch=teacher.school_branch
        ).values_list("id", flat=True)

        students = (
            Student.objects.filter(
                section_id__in=teacher_sections, school=teacher.school, is_paused=False
            )
            .select_related("user", "standard", "section")
            .order_by("standard__name", "section__name", "user__name")
        )  # Sort by standard

        classroom_analytics = []
        assignment_analytics = []

        for student in students:
            classroom_data = self.get_classroom_analytics(student, start_date, end_date)
            assignment_data = self.get_assignment_analytics(
                student, start_date, end_date
            )

            # NOTE: Convert standard to string here
            classroom_data["standard_name"] = str(
                student.standard.name
            )  # or str(student.standard) if standard is integer field
            assignment_data["standard_name"] = str(student.standard.name)

            classroom_analytics.append(classroom_data)
            assignment_analytics.append(assignment_data)

        return {
            "classroom_analytics": classroom_analytics,
            "assignment_analytics": assignment_analytics,
        }

    @action(methods=["get"], detail=False)
    def students(self, request, *args, **kwargs):
        """Get student analytics with improved date formatting and sorting"""

        try:
            teacher = Teacher.objects.get(user_id=request.user.id)
        except Teacher.DoesNotExist:
            return Response(
                {"error": "Teacher not found."}, status=status.HTTP_404_NOT_FOUND
            )

        start_date_str = request.GET.get("start_date")
        end_date_str = request.GET.get("end_date")

        # Parse and validate dates
        try:
            start_date = None
            end_date = None

            if start_date_str:
                start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()

            if end_date_str:
                end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()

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

        # Format dates in human-readable format
        readable_start_date = start_date.strftime("%d %b %Y") if start_date else None
        readable_end_date = end_date.strftime("%d %b %Y") if end_date else None

        # Prepare response data
        response_data = {
            "start_date": readable_start_date,
            "end_date": readable_end_date,
            "has_date_filter": bool(start_date and end_date),
            "classroom_table_default": teacher.classroom_table_default,
        }

        if start_date and end_date:
            analytics_data = self.get_analytics_data(teacher, start_date, end_date)
            response_data.update(
                {
                    "classroom_reading": analytics_data["classroom_analytics"],
                    "assignment_reading": analytics_data["assignment_analytics"],
                }
            )
        else:
            response_data.update(
                {
                    "classroom_reading": [],
                    "assignment_reading": [],
                }
            )

        return Response(data=response_data, status=status.HTTP_200_OK)

        # try:
        #     teacher = Teacher.objects.get(user_id=request.user.id)
        # except Teacher.DoesNotExist:
        #     return Response({"error": "Teacher not found."}, status=status.HTTP_404_NOT_FOUND)

        # start_date_str = request.GET.get("start_date")
        # end_date_str = request.GET.get("end_date")

        # try:
        #     start_date = datetime.strptime(start_date_str, "%Y-%m-%d") if start_date_str else None
        #     end_date = datetime.strptime(end_date_str, "%Y-%m-%d") if end_date_str else None
        #     if start_date and end_date and start_date > end_date:
        #         return Response({"error": "start_date cannot be after end_date."}, status=status.HTTP_400_BAD_REQUEST)
        # except ValueError:
        #     return Response({"error": "Invalid date format. Use YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)

        # # Get analytics data
        # analytics_data = self.get_analytics_data(teacher, start_date, end_date)

        # # Prepare response data
        # response_data = {
        #     "start_date": start_date_str,
        #     "end_date": end_date_str,
        #     "has_date_filter": bool(start_date_str or end_date_str),
        # }

        # if start_date and end_date:
        #     response_data.update({
        #         "classroom_reading": list(analytics_data['classroom_analytics'].values()),
        #         "assignment_reading": list(analytics_data['assignment_analytics'].values()),
        #     })
        # else:
        #     response_data.update({
        #         "classroom_reading": [],
        #         "assignment_reading": [],
        #     })

        # return Response(data=response_data, status=status.HTTP_200_OK)

    # @action(methods=["get"], detail=False)
    # def students(self, request, *args, **kwargs):
    #     try:
    #         teacher = Teacher.objects.get(user_id=request.user.id)
    #     except Teacher.DoesNotExist:
    #         return Response({"error": "Teacher not found."}, status=status.HTTP_404_NOT_FOUND)

    #     start_date_str = request.GET.get("start_date")
    #     end_date_str = request.GET.get("end_date")

    #     try:
    #         start_date = datetime.strptime(start_date_str, "%Y-%m-%d") if start_date_str else None
    #         end_date = datetime.strptime(end_date_str, "%Y-%m-%d") if end_date_str else None
    #         if start_date and end_date and start_date > end_date:
    #             return Response({"error": "start_date cannot be after end_date."}, status=status.HTTP_400_BAD_REQUEST)
    #     except ValueError:
    #         return Response({"error": "Invalid date format. Use YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)
    #     score_filters = Q(session__teacher=teacher)
    #     if start_date:
    #         score_filters &= Q(submitted_at__date__gte=start_date)
    #     if end_date:
    #         score_filters &= Q(submitted_at__date__lte=end_date)

    #     avg_score_subquery = SessionStudentSubmissionMap.objects.filter(
    #         score_filters,
    #         student=OuterRef('pk')
    #     ).values('student').annotate(avg_score=Avg('score')).values('avg_score')
    #     students = Student.objects.filter(
    #         school__name=teacher.school.name,
    #         section__teachers__user_id=teacher.user.id
    #     ).distinct().annotate(classroom_avg_score=Subquery(avg_score_subquery))

    #     sections = Section.objects.filter(
    #         teachers__user_id=teacher.user.id,
    #         school_branch=teacher.school_branch
    #     ).select_related("standard").prefetch_related("section_students").annotate(standard_section=Concat("standard__name", "name"))
    #     serializer = SectionSerializer(sections, many=True, context={"students_with_scores": students})

    #    return Response(data=serializer.data, status=status.HTTP_200_OK)
    @action(methods=["get"], detail=False)
    def dashboard(self, request, *args, **kwargs):
        return Response(
            data={
                "app_version": request.user.app_version,
                "textbook_model_reading": request.user.textbook_model_reading,
            },
            status=status.HTTP_200_OK,
        )

    @action(methods=["post"], detail=False, url_path="update-preferences")
    def update_preferences(self, request, *args, **kwargs):
        """
        Update multiple section-textbook preferences in bulk
        Expects an array of preference objects
        """
        preferences_data = request.data

        # Validate that we have a list of preferences
        if not isinstance(preferences_data, list):
            return Response(
                data={"detail": "Expected a list of preference objects"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not preferences_data:
            return Response(
                data={"detail": "No preferences provided"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        errors = []
        updated_preferences = []

        # Use transaction to ensure all updates succeed or all fail
        try:
            with transaction.atomic():
                for idx, pref_data in enumerate(preferences_data):
                    # Validate required fields
                    textbook_id = pref_data.get("textbook_id")
                    section_id = pref_data.get("section_id")
                    assignment_default = pref_data.get("assignment_default")
                    classroom_default = pref_data.get("classroom_default")

                    if not textbook_id or not section_id:
                        errors.append(
                            {
                                "index": idx,
                                "error": "textbook_id and section_id are required",
                            }
                        )
                        continue

                    try:
                        # Validate that textbook and section exist
                        textbook = Textbook.objects.get(id=textbook_id)
                        section = Section.objects.get(id=section_id)

                        # Prepare update fields
                        update_fields = {}
                        if assignment_default is not None:
                            update_fields["assignment_default"] = assignment_default
                        if classroom_default is not None:
                            update_fields["classroom_default"] = classroom_default

                        # Reset assignment_default for other textbooks in this section if setting to True
                        if assignment_default is True:
                            SectionTextbookPreference.objects.filter(
                                section=section, assignment_default=True
                            ).exclude(textbook=textbook).update(
                                assignment_default=False
                            )

                        # Reset classroom_default for other textbooks in this section if setting to True
                        if classroom_default is True:
                            SectionTextbookPreference.objects.filter(
                                section=section, classroom_default=True
                            ).exclude(textbook=textbook).update(classroom_default=False)

                        # Create or update the preference
                        (
                            preference_obj,
                            created,
                        ) = SectionTextbookPreference.objects.update_or_create(
                            section=section, textbook=textbook, defaults=update_fields
                        )

                        updated_preferences.append(
                            {
                                "section_id": section_id,
                                "textbook_id": textbook_id,
                                "created": created,
                                "preference_id": preference_obj.id,
                            }
                        )

                    except Textbook.DoesNotExist:
                        errors.append(
                            {
                                "index": idx,
                                "error": f"Textbook with id {textbook_id} not found",
                            }
                        )
                    except Section.DoesNotExist:
                        errors.append(
                            {
                                "index": idx,
                                "error": f"Section with id {section_id} not found",
                            }
                        )
                    except Exception as e:
                        errors.append(
                            {"index": idx, "error": f"Unexpected error: {str(e)}"}
                        )

                # If there are any errors, rollback the transaction
                if errors:
                    raise Exception("Validation errors occurred")

            return Response(
                data={
                    "detail": "All preferences updated successfully",
                    "updated_count": len(updated_preferences),
                    "updated_preferences": updated_preferences,
                },
                status=status.HTTP_200_OK,
            )

        except Exception:
            return Response(
                data={
                    "detail": "Failed to update preferences",
                    "errors": errors,
                    "partial_success": False,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )


@extend_schema(tags=["Subscriptions"])
class SubscriptionViewSet(ReadOnlyModelViewSet):
    """
    Public endpoint: only GET is allowed.
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    serializer_class = SubscriptionSerializer
    lookup_field = "id"
    pagination_class = None
    queryset = Subscription.objects.all()

    def get_queryset(self):
        queryset = Subscription.objects.filter(is_active=True)
        feature_param = self.request.query_params.get("feature")

        if feature_param:
            feature_keys = [f.strip() for f in feature_param.split(",")]
            queryset = queryset.filter(features__key__in=feature_keys).distinct()

        # Apply ordering *after* filtering
        queryset = queryset.order_by(F("plan_sequence_number").asc(nulls_last=True))

        return queryset


@extend_schema(tags=["User Subscriptions"])
class UserSubscriptionViewSet(ModelViewSet):
    """CRUD for user's individual subscriptions"""

    queryset = UserSubscription.objects.all()
    serializer_class = UserSubscriptionSerializer
    lookup_field = "id"
    pagination_class = None

    @action(detail=False, methods=["get"], url_path="user/(?P<user_id>[^/.]+)")
    def user_subscriptions(self, request, user_id=None):
        """Get subscriptions of a specific user by user_id"""
        subs = UserSubscription.objects.filter(user_id=user_id)
        serializer = self.get_serializer(subs, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=["get"], url_path="me", permission_classes=[IsAuthenticated])
    def current_user_subscriptions(self, request):
        """
        Get subscriptions of the logged-in user,
        optionally filtered by status (active, expired, etc.).
        """
        status = request.query_params.get("status")

        subs = UserSubscription.objects.filter(user=request.user)

        # Filter by status if provided
        if status:
            subs = subs.filter(status=status.lower())

        subs = subs.order_by("-created_at")

        serializer = self.get_serializer(subs, many=True)
        return Response(serializer.data)

    def create(self, request, *args, **kwargs):
        subscription_id = request.data.get("subscription")
        if not subscription_id:
            return Response({"error": "subscription field is required"}, status=400)

        try:
            plan = Subscription.objects.get(id=subscription_id)
        except Subscription.DoesNotExist:
            return Response({"error": "Invalid subscription ID"}, status=400)

        feature_keys = list(plan.features.values_list("key", flat=True))

        user_sub = UserSubscription.objects.create(
            user=request.user,
            subscription=plan,
            status="pending",
            start_date=request.data.get("start_date"),
            end_date=request.data.get("end_date"),
            # end_date=timezone.now() + timedelta(days=plan.duration_days),
            notes=request.data.get("notes", ""),
            quiz="quiz" in feature_keys,
            read_aloud="read-aloud" in feature_keys,
        )

        serializer = self.get_serializer(user_sub)
        return Response(serializer.data, status=201)

    @action(detail=False, methods=["patch"], url_path="seen", permission_classes=[IsAuthenticated])
    def mark_all_seen(self, request):
        """
        Mark all subscriptions of the current user as seen.
        """
        user = request.user

        updated_count = UserSubscription.objects.filter(
            user=user, is_seen=False
        ).update(is_seen=True)

        return Response(
            {
                "detail": f"{updated_count} subscription(s) marked as seen.",
                "status": "success",
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(tags=["Admin - Profile Images"])
class PreloadedProfileImageViewSet(ModelViewSet):
    """
    Admin endpoints to manage preloaded profile images.
    Allows admins to create, read, update, and delete profile images.
    """
    queryset = PreloadedProfileImage.objects.all()
    permission_classes = [IsAuthenticated]
    
    def get_serializer_class(self):
        """Use admin serializer for all operations"""
        return PreloadedProfileImageAdminSerializer
    
    def get_permissions(self):
        """
        Ensure only admin users can perform actions except list (which is read-only for all).
        """
        if self.action in ['list', 'retrieve']:
            permission_classes = [IsAuthenticated]
        else:
            permission_classes = [IsAuthenticated]
        return [permission() for permission in permission_classes]
    
    def perform_create(self, serializer):
        """Ensure only admin can create"""
        if not self.request.user.is_staff:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Only admin users can create profile images.")
        serializer.save()
    
    def perform_update(self, serializer):
        """Ensure only admin can update"""
        if not self.request.user.is_staff:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Only admin users can update profile images.")
        serializer.save()
    
    def perform_destroy(self, instance):
        """Ensure only admin can delete"""
        if not self.request.user.is_staff:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Only admin users can delete profile images.")
        instance.delete()


class UserListPagination(PageNumberPagination):
    page_size = 100               # default
    page_size_query_param = "size"
    max_page_size = 1000          # upper limit


class UserListView(ListAPIView):
    serializer_class = UserListSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = UserListPagination

    def get_queryset(self):
        queryset = User.objects.all().select_related(
            "student__school_branch",
            "student__standard",
            "teacher__school_branch",
        )

        branch_id = self.request.query_params.get("branch")
        user_type = self.request.query_params.get("type")  # student / teacher / staff
        search = self.request.query_params.get("search")

        # Filter by school branch
        if branch_id:
            queryset = queryset.filter(
                Q(student__school_branch_id=branch_id)
                | Q(teacher__school_branch_id=branch_id)
            )

        # Filter by user type
        if user_type == "student":
            queryset = queryset.filter(is_student=True)
        elif user_type == "teacher":
            queryset = queryset.filter(is_teacher=True)
        elif user_type == "staff":
            queryset = queryset.filter(is_staff=True)

        # Search
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(username__icontains=search)
            )

        return queryset.order_by("name")


class TeacherCreditWalletListAPIView(ListAPIView):
    serializer_class = TeacherCreditSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user

        # assuming user has a related Teacher object
        return TeacherCreditWallet.objects.filter(
            teacher=user.teacher,
            is_active=True,
        ).order_by("-valid_from")


@extend_schema(tags=["User Preferences"])
class UserPreferencesViewSet(RetrieveModelMixin, UpdateModelMixin, GenericViewSet):
    """
    API ViewSet for managing user translation preferences.
    Allows users to get and update their language preference settings by user_id.
    """
    serializer_class = UserPreferencesSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = "user_id"
    lookup_url_kwarg = "id"

    def get_object(self):
        """
        Get or create the preferences object for the specified user.
        Validates that the requested user_id matches the current authenticated user.
        """
        # Get the user_id from URL
        lookup_url_kwarg = self.lookup_url_kwarg or self.lookup_field
        user_id = self.kwargs.get(lookup_url_kwarg)
        
        # Verify the user is accessing their own preferences
        if str(self.request.user.id) != str(user_id):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You can only access your own preferences.")
        
        # Get or create preferences for the user
        preferences, _ = UserPreferences.objects.get_or_create(user_id=user_id)
        return preferences

    def get_queryset(self):
        """Only return preferences for the current user"""
        return UserPreferences.objects.filter(user=self.request.user)

