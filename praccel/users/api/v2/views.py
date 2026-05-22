from collections import defaultdict
from datetime import datetime, timedelta

from django.db.models import Avg, Count
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from praccel.assignment.models import (
    Assignment,
    ReadingContentWordsMapping,
    StudentReadingContentMap,
    SubmittedRecordings,
)
from praccel.classroom.models import SessionStudentSubmissionMap
from praccel.school.models import Section
from praccel.users.api.serializers import TeacherSerializer
from praccel.users.models import Student, Teacher


class TeacherViewStudentViewSet(ModelViewSet):
    serializer_class = TeacherSerializer
    queryset = Teacher.objects.all()

    def get_classroom_analytics(self, student, start_date, end_date):
        end_date_next = end_date + timedelta(days=1)

        classroom_sessions = SessionStudentSubmissionMap.objects.filter(
            student=student,
            submitted_at__range=[start_date, end_date_next],
            is_submitted=True,
        ).select_related("reading_content")

        avg_score = (
            classroom_sessions.aggregate(avg_score=Avg("score"))["avg_score"] or 0
        )

        difficult_words_data = (
            classroom_sessions.prefetch_related("misspelled_words__word_content")
            .values("misspelled_words__word_content__word")
            .annotate(mistake_count=Count("misspelled_words__word_content__word"))
            .filter(mistake_count__gte=1)
            .order_by("-mistake_count")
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
        improved_words = set()
        difficult_words = set()
        new_challenge_words = set()

        reading_content_ids = list(
            StudentReadingContentMap.objects.filter(
                assignment__in=assignments,
                student=student,
            ).values_list("reading_content_id", flat=True)
        )

        if not reading_content_ids:
            return {
                "improved_words": [],
                "difficult_words": [],
                "new_challenge_words": [],
            }

        word_mappings = list(
            ReadingContentWordsMapping.objects.filter(
                reading_content_id__in=reading_content_ids
            ).select_related("word_content", "reading_content")
        )

        all_recordings = (
            SubmittedRecordings.objects.filter(
                student=student,
                reading_content_id__in=reading_content_ids,
            )
            .prefetch_related("misspelled_words")
            .order_by("reading_content_id", "created")
        )

        recordings_by_content = defaultdict(list)
        for rec in all_recordings:
            recordings_by_content[rec.reading_content_id].append(rec)

        for wm in word_mappings:
            mapping_id = wm.id
            content_id = wm.reading_content_id
            word = wm.word_content.word

            content_recordings = recordings_by_content.get(content_id, [])
            if not content_recordings:
                continue

            content_recordings.sort(key=lambda r: r.created)

            first_attempt = content_recordings[0]
            submitted_attempts = [r for r in content_recordings if r.is_submitted]
            last_attempt = submitted_attempts[-1] if submitted_attempts else content_recordings[-1]

            first_mistake = any(mw.id == mapping_id for mw in first_attempt.misspelled_words.all())
            last_mistake = any(mw.id == mapping_id for mw in last_attempt.misspelled_words.all())

            if first_mistake and not last_mistake:
                improved_words.add(word)
            elif first_mistake and last_mistake:
                difficult_words.add(word)
            elif not first_mistake and last_mistake:
                new_challenge_words.add(word)

        return {
            "improved_words": sorted(improved_words),
            "difficult_words": sorted(difficult_words),
            "new_challenge_words": sorted(new_challenge_words),
        }

    def get_assignment_analytics(self, student, start_date, end_date):
        assignments = Assignment.objects.filter(
            created__date__gte=start_date,
            created__date__lte=end_date,
            student_wise_reading_contents__student=student,
        ).distinct()

        if not assignments.exists():
            return self._empty_assignment_analytics(student)

        reading_content_ids = list(
            StudentReadingContentMap.objects.filter(
                assignment__in=assignments,
                student=student,
            ).values_list("reading_content_id", flat=True)
        )

        assignment_recordings = SubmittedRecordings.objects.filter(
            student=student,
            reading_content_id__in=reading_content_ids,
            is_submitted=True,
            modified__date__gte=start_date,
            modified__date__lte=end_date,
        ).order_by("reading_content_id", "modified")

        if not assignment_recordings.exists():
            return self._empty_assignment_analytics(student)

        first_attempts, last_attempts, all_scores = [], [], []
        recordings_by_content = defaultdict(list)

        for rec in assignment_recordings:
            recordings_by_content[rec.reading_content_id].append(rec)
            if rec.score is not None:
                all_scores.append(rec.score)

        for recs in recordings_by_content.values():
            recs.sort(key=lambda r: r.modified)

            first_scored = next((r.score for r in recs if r.score is not None), None)
            last_scored = next((r.score for r in reversed(recs) if r.score is not None), None)

            if first_scored is not None:
                first_attempts.append(first_scored)
            if last_scored is not None:
                last_attempts.append(last_scored)

        words = self.get_word_analysis_for_assignments(student, assignments)

        return {
            "student_id": student.user.id,
            "student_name": student.user.name,
            "username": student.user.username,
            "standard_name": student.standard.name,
            "section_name": student.section.name,
            "roll_no": student.roll_no,
            "first_attempt_avg_score": round(sum(first_attempts) / len(first_attempts), 2)
            if first_attempts else 0,
            "last_attempt_avg_score": round(sum(last_attempts) / len(last_attempts), 2)
            if last_attempts else 0,
            "overall_avg_score": round(sum(all_scores) / len(all_scores), 2)
            if all_scores else 0,
            "improved_words": ", ".join(words["improved_words"]),
            "no_of_improved_words": len(words["improved_words"]),
            "difficult_words": ", ".join(words["difficult_words"]),
            "no_of_difficult_words": len(words["difficult_words"]),
            "new_challenge_words": ", ".join(words["new_challenge_words"]),
            "no_of_new_challenge_words": len(words["new_challenge_words"]),
        }

    def _empty_assignment_analytics(self, student):
        return {
            "student_id": student.user.id,
            "student_name": student.user.name,
            "username": student.user.username,
            "standard_name": student.standard.name,
            "section_name": student.section.name,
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
        teacher_sections = Section.objects.filter(
            teachers__user_id=teacher.user.id,
            school_branch=teacher.school_branch,
        ).values_list("id", flat=True)

        students = Student.objects.filter(
            section_id__in=teacher_sections,
            school=teacher.school,
            is_paused=False,
        ).select_related("user", "standard", "section")

        classroom_analytics = []
        assignment_analytics = []

        for student in students:
            classroom_analytics.append(
                self.get_classroom_analytics(student, start_date, end_date)
            )
            assignment_analytics.append(
                self.get_assignment_analytics(student, start_date, end_date)
            )

        return {
            "classroom_analytics": classroom_analytics,
            "assignment_analytics": assignment_analytics,
        }

    def _get_teacher_and_dates(self, request):
        """Utility to fetch teacher object and validate date inputs"""
        try:
            teacher = Teacher.objects.get(user_id=request.user.id)
        except Teacher.DoesNotExist:
            return (
                None,
                None,
                None,
                Response(
                    {"error": "Teacher not found."}, status=status.HTTP_404_NOT_FOUND
                ),
            )

        start_date_str = request.GET.get("start_date")
        end_date_str = request.GET.get("end_date")

        try:
            start_date = (
                datetime.strptime(start_date_str, "%Y-%m-%d").date()
                if start_date_str
                else None
            )
            end_date = (
                datetime.strptime(end_date_str, "%Y-%m-%d").date()
                if end_date_str
                else None
            )
            if start_date and end_date and start_date > end_date:
                return (
                    None,
                    None,
                    None,
                    Response(
                        {"error": "start_date cannot be after end_date."},
                        status=status.HTTP_400_BAD_REQUEST,
                    ),
                )
        except ValueError:
            return (
                None,
                None,
                None,
                Response(
                    {"error": "Invalid date format. Use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                ),
            )

        return teacher, start_date, end_date, None

    @action(methods=["get"], detail=False, url_path="classroom-reading")
    def classroom_reading(self, request, *args, **kwargs):
        """Return only classroom reading analytics"""
        teacher, start_date, end_date, error = self._get_teacher_and_dates(request)
        if error:
            return error

        if not (start_date and end_date):
            return Response(
                {"error": "Please provide both start_date and end_date."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        analytics_data = self.get_analytics_data(teacher, start_date, end_date)
        readable_start = start_date.strftime("%d %b %Y")
        readable_end = end_date.strftime("%d %b %Y")

        return Response(
            {
                "start_date": readable_start,
                "end_date": readable_end,
                "classroom_reading": analytics_data["classroom_analytics"],
            },
            status=status.HTTP_200_OK,
        )

    @action(methods=["get"], detail=False, url_path="assignment-reading")
    def assignment_reading(self, request, *args, **kwargs):
        """Return only assignment reading analytics"""
        teacher, start_date, end_date, error = self._get_teacher_and_dates(request)
        if error:
            return error

        if not (start_date and end_date):
            return Response(
                {"error": "Please provide both start_date and end_date."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        analytics_data = self.get_analytics_data(teacher, start_date, end_date)
        readable_start = start_date.strftime("%d %b %Y")
        readable_end = end_date.strftime("%d %b %Y")

        return Response(
            {
                "start_date": readable_start,
                "end_date": readable_end,
                "assignment_reading": analytics_data["assignment_analytics"],
            },
            status=status.HTTP_200_OK,
        )
