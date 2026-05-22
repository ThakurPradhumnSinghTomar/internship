from django.db.models import Prefetch, Q
from django.utils import timezone
from django.utils.dateparse import parse_date

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from praccel.assignment.api.serializers import ReadingContentAudioSerializer
from praccel.assignment.models import (
    ReadingContent,
    ReadingContentAudios,
    ReadingContentWordsMapping,
)
from praccel.school.models import Section, Standard, Textbook, TextbookChapter
from praccel.users.models import CreditWallet, Student, Teacher

from .models import (
    ClassroomSession,
    ClassroomVideo,
    SessionStudentSubmissionMap,
    DrawingActivity,
    GameSession,
    GamePlayerResult,
)
from .serializers import (
    ClassroomVideoSerializer,
    CreateSessionSerializer,
    CreditWalletSerializer,
    ReadingContentSerializer,
    StudentSerializer,
    DrawingSubmitSerializer,
    GameSubmitSerializer,
)


@extend_schema(
    tags=["Classrooms"],  # 👈 this groups it in Swagger UI
    summary="Create a classroom session",
    description="Endpoint for teachers to create a classroom session.",
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_session(request):
    if request.method == "POST":
        try:
            teacher_id = request.user.teacher.id
            mutable_data = request.data.copy()
            standard_name = str(mutable_data["standard"])
            mutable_data["teacher"] = teacher_id
            # mutable_data["textbook_id"] = mutable_data["textbook_id"]
            standard_id = Standard.objects.get(name=standard_name)
            mutable_data["standard"] = standard_id.id
            # print(mutable_data)
            textbook_id = mutable_data.pop("textbook_id", None)
            if textbook_id is not None:
                mutable_data["textbook"] = textbook_id

            section_id = mutable_data.get("section")
            if not section_id:
                return Response(
                    {"error": "Section ID is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            section = Section.objects.get(id=section_id)
            if section.deactivate_date and timezone.now() > section.deactivate_date:
                return Response(
                    {
                        "error": f"Cannot create session: Section '{section.standard.name}{section.name}' has been deactivated on {section.deactivate_date.date()}."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # If reading_standard not provided, default to class standard
            if "reading_standard" not in mutable_data or not mutable_data.get("reading_standard"):
                mutable_data["reading_standard"] = standard_id.id
            
            serializer = CreateSessionSerializer(data=mutable_data)
            if serializer.is_valid():
                session = serializer.save()
                response_data = serializer.data
                # print(response_data)
                response_data["session_id"] = session.id
                response_data["standard"] = standard_name
                response_data["reading_standard"] = session.reading_standard.name if session.reading_standard else standard_name
                # print(response_data)
                return Response(response_data, status=status.HTTP_201_CREATED)
            else:
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(
    tags=["Classrooms"],
    summary="Update session reading standard",
    description="Allow teachers to change which standard's content is read for a session",
)
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_session_reading_standard(request):
    # Update the reading standard for a classroom session.
    try:
        session_id = request.data.get("session_id")
        reading_standard_name = request.data.get("reading_standard")
        
        if not session_id or not reading_standard_name:
            return Response(
                {"error": "Both 'session_id' and 'reading_standard' are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        # Get the session
        try:
            session = ClassroomSession.objects.get(id=session_id)
        except ClassroomSession.DoesNotExist:
            return Response(
                {"error": "Session not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        
        # Verify teacher owns this session
        if session.teacher.user_id != request.user.id:
            return Response(
                {"error": "You can only modify your own sessions."},
                status=status.HTTP_403_FORBIDDEN,
            )
        
        # Get the reading standard
        try:
            reading_standard = Standard.objects.get(name=reading_standard_name)
        except Standard.DoesNotExist:
            return Response(
                {"error": f"Standard '{reading_standard_name}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        
        # Update the session
        session.reading_standard = reading_standard
        session.save()
        
        return Response(
            {
                "message": f"Session reading standard updated to {reading_standard_name}",
                "session_id": session.id,
                "class_standard": session.standard.name,
                "reading_standard": reading_standard.name,
            },
            status=status.HTTP_200_OK,
        )
    
    except Exception as e:
        return Response(
            {"error": str(e)},
            status=status.HTTP_400_BAD_REQUEST,
        )


@extend_schema(tags=["Classrooms"], summary="Get students")
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_students(request):
    try:
        session_id = request.GET.get("session_id")
        reading_content_id = request.GET.get("reading_content_id")

        if not session_id:
            return Response(
                {
                    "error": "Parameter 'session_id' is required."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            session = ClassroomSession.objects.get(id=session_id)
        except ClassroomSession.DoesNotExist:
            return Response(
                {"error": "Session not found."}, status=status.HTTP_404_NOT_FOUND
            )
        
        # Extract standard and section from session object
        standard_name = session.standard.name
        section_name = session.section.name
        
        try:
            teacher = Teacher.objects.get(user_id=request.user.id)
        except Teacher.DoesNotExist:
            return Response(
                {"error": "Teacher not found."}, status=status.HTTP_404_NOT_FOUND
            )

        students = Student.objects.filter(
            school__name=teacher.school.name,
            section__standard__name=standard_name,
            section__name=section_name,
            is_paused=False,
        ).distinct()
        # print(students)
        response_data = []
        for student in students:
            # print(student)
            submission_query = SessionStudentSubmissionMap.objects.filter(
                session=session, student=student, is_submitted=True
            )

            if reading_content_id:
                submission_query = submission_query.filter(
                    reading_content_id=reading_content_id
                )
            submission_count = SessionStudentSubmissionMap.objects.filter(
                session=session, student=student, reading_content_id=reading_content_id
            ).count()
            remaining_count = max(
                0, student.section.classroom_reading_limit - submission_count
            )

            submission = submission_query.first()
            expert_audio = None
            if reading_content_id:
                reading_content = ReadingContent.objects.filter(
                    id=reading_content_id
                ).first()
                if reading_content:
                    raw_expert_audio = ReadingContentAudios.objects.filter(
                        reading_content=reading_content, default=True
                    ).first()
                    # print(f"Raw expert audio: {raw_expert_audio}")
                    if raw_expert_audio:

                        expert_audio = ReadingContentAudioSerializer(
                            raw_expert_audio
                        ).data["expert_audio"]
                        # print(expert_audio.data)
            score = submission.score if submission else None
            misspelled_words = []

            # if submission:
            #     misspelled_words = submission_query.values(
            #         'misspelled_words__index',
            #         'misspelled_words__word_content__word'
            #     ).annotate(
            #         index=F('misspelled_words__index'),
            #         word=F('misspelled_words__word_content__word'),
            #         audio=F('misspelled_words__word_content__expert_audios__expert_audio')
            #     ).distinct('misspelled_words__index', 'misspelled_words__word_content__word')
            wrong_words = submission_query.values("misspelled_words")
            for words in wrong_words:
                word_id = words.get("misspelled_words")
                if word_id:
                    mapping = (
                        ReadingContentWordsMapping.objects.select_related(
                            "word_content"
                        )
                        .prefetch_related("word_content__expert_audios__expert")
                        .filter(id=word_id)
                        .first()
                    )
                    if mapping and mapping.word_content:
                        word_content = mapping.word_content
                        expert_audio_url = None
                        expert_name = None

                        default_audio = word_content.expert_audios.filter(
                            default=True
                        ).first()
                        if default_audio and default_audio.expert_audio:
                            expert_audio_url = default_audio.expert_audio.url
                            expert_name = (
                                default_audio.expert.expert_name
                                if default_audio.expert
                                else None
                            )

                        if not expert_audio_url:
                            section_expert = (
                                student.section.expert if student.section else None
                            )
                            if section_expert:
                                expert_audio_obj = word_content.expert_audios.filter(
                                    expert=section_expert
                                ).first()
                                if expert_audio_obj and expert_audio_obj.expert_audio:
                                    expert_audio_url = expert_audio_obj.expert_audio.url
                                    expert_name = expert_audio_obj.expert.expert_name

                        misspelled_words.append(
                            {
                                "id": mapping.id,
                                "word": word_content.word,
                                "expert_audio": expert_audio_url,
                                "expert_name": expert_name,
                            }
                        )

            student_data = StudentSerializer(student).data

            student_data["has_submitted"] = submission is not None
            student_data["remaining_count"] = remaining_count
            student_data["total_count"] = student.section.classroom_reading_limit
            if reading_content_id:
                student_data["score"] = round(score, 2) if score is not None else None
                student_data["misspelled_words"] = list(misspelled_words)
                student_data["expert_audio"] = expert_audio
                student_data["student_audio"] = (
                    submission.submission_file.url if submission else None
                )
                # print(f"Submission file: {submission.submission_file}")
                # print(f"expert audio: {student_data['expert_audio']}")
            else:
                student_data["score"] = None

            response_data.append(student_data)
            # print(response_data)

        return Response(response_data, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(tags=["Classrooms"], summary="Get sessions")
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_sessions(request):
    try:
        teacher = request.user
        standard_name = request.GET.get("standard")
        section_name = request.GET.get("section")
        # print(section_name)
        if not standard_name or not section_name:
            return Response(
                {"error": "Parameters 'standard' and 'section' are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        active_sections = Section.objects.filter(
            Q(deactivate_date__isnull=True) | Q(deactivate_date__gt=timezone.now()),
            name__iexact=section_name,
            standard__name__iexact=standard_name,
        )
        # print(active_sections)
        if not active_sections.exists():
            return Response(
                {
                    "error": f"No active sections found for '{standard_name} {section_name}'."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Step 2: Fetch sessions for all matching section IDs
        section_ids = active_sections.values_list("id", flat=True)

        # if section.deactivate_date and timezone.now() > section.deactivate_date:
        #     return Response(
        #         {"error": f"Cannot create session: Section '{section.standard.name}{section.name}' has been deactivated on {section.deactivate_date.date()}."},
        #         status=status.HTTP_400_BAD_REQUEST
        #     )
        # print(f"Standard: {standard_name}, Section: {section_name}, Teacher id : {teacher.teacher.id}")
        # Add this to your view temporarily
        # all_teacher_sessions = ClassroomSession.objects.filter(teacher_id=teacher.teacher.id)
        # print(f"Total sessions for teacher {teacher.teacher.id}: {all_teacher_sessions.count()}")
        # for session in all_teacher_sessions:
        #     print(f"Session: {session.title}, Standard: {session.standard.name}, Section: {session.section.name}")
        past_sessions = ClassroomSession.objects.filter(
            teacher_id=teacher.teacher.id,
            standard__name__iexact=str(standard_name),
            section_id__in=section_ids,
        ).values(
            "id",
            "title",
            "type",
            "start_time",
            "end_time",
            "is_active",
            "textbook_chapter__id",
            "textbook_chapter__title",
            "textbook__id",
            "created_at",
            "section__name",
            "standard__name",
            "reading_standard__name",
        )
        return Response(data=list(past_sessions), status=status.HTTP_200_OK)

    except Exception as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(tags=["Classrooms"], summary="Get textbook chapters")
@api_view(["GET"])
@permission_classes([AllowAny])
def get_textbook_chapters(request):
    try:
        textbook_id = request.GET.get("id")
        if not textbook_id:
            return Response(
                {"error": "'id' parameter is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            textbook = Textbook.objects.get(id=textbook_id)
        except Textbook.DoesNotExist:
            return Response(
                {"error": "Textbook not found."}, status=status.HTTP_404_NOT_FOUND
            )
        chapters = TextbookChapter.objects.filter(textbook=textbook)
        reading_content = ReadingContent.objects.filter(textbook_chapter__in=chapters)
        serializer = ReadingContentSerializer(reading_content, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(tags=["Classrooms"], summary="Get story passages")
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_story(request):
    try:
        standard = request.GET.get("standard")
        session_id = request.GET.get("session_id")
        reading_standard = request.GET.get("reading_standard")
        
        # Priority 1: If reading_standard parameter is explicitly provided, validate and use it
        if reading_standard:
            try:
                Standard.objects.get(name=reading_standard)
                standard = reading_standard
            except Standard.DoesNotExist:
                return Response(
                    {"error": f"Reading standard '{reading_standard}' does not exist."},
                    status=status.HTTP_404_NOT_FOUND,
                )
        
        # Priority 2: If session_id provided, use session's reading_standard
        elif session_id:
            try:
                session = ClassroomSession.objects.get(id=session_id)
                standard = session.reading_standard.name if session.reading_standard else session.standard.name
            except ClassroomSession.DoesNotExist:
                return Response(
                    {"error": "Session not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
        
        # Priority 3: Fallback to standard parameter
        if not standard:
            return Response(
                {"error": "Standard parameter, reading_standard parameter, or valid session_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        stories = (
            ReadingContent.objects.filter(
                type="passage",
                standard__name=standard,
                active=True,
                textbook_listening=False,
            )
            .prefetch_related(
                "content_images",
                Prefetch(
                    "expert_audios",
                    queryset=ReadingContentAudios.objects.filter(
                        default=True
                    ).select_related("expert"),
                ),
            )
            .order_by("id")  # Sort by ID for consistency instead of random order
        )

        if not stories.exists():
            return Response(
                {"message": "No stories found for the specified standard."},
                status=status.HTTP_404_NOT_FOUND,
            )

        story_list = []
        for story in stories:
            images = story.content_images.all()
            expert_audios = story.expert_audios.all()

            images_data = [
                {
                    "word_index": img.word_index,
                    "high_resolution": img.high_resolution.url
                    if img.high_resolution
                    else None,
                    "medium_resolution": img.medium_resolution.url
                    if img.medium_resolution
                    else None,
                    "low_resolution": img.low_resolution.url
                    if img.low_resolution
                    else None,
                }
                for img in images
            ]

            expert_audios_data = [
                {
                    "expert_name": audio.expert.expert_name,
                    "audio_url": audio.expert_audio.url if audio.expert_audio else None,
                }
                for audio in expert_audios
            ]

            story_list.append(
                {
                    "id": story.id,
                    "title": story.title,
                    "content": story.content,
                    "images": images_data,
                    "expert_audios": expert_audios_data,
                }
            )

        return Response(data=story_list, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(tags=["Classrooms"], summary="get classroom reading submittions ")
@api_view(["GET"])
@permission_classes([AllowAny])
def get_student_classroom_submissions(request):

    try:
        reading_content_id = request.GET.get("id")

        if not reading_content_id:
            return Response(
                {"error": "Missing 'id' parameter"}, status=status.HTTP_400_BAD_REQUEST
            )

        passage_submissions = SessionStudentSubmissionMap.objects.filter(
            reading_content__id=reading_content_id
        )

        if not passage_submissions.exists():
            return Response(
                {"message": "No submissions found"}, status=status.HTTP_404_NOT_FOUND
            )

        # Manually converting queryset to list of dictionaries
        data = list(passage_submissions.values())

        return Response(data, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class TeacherSubmissionSummaryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user

        if not user.is_teacher:
            return Response(
                {"detail": "Only teachers can access this data."},
                status=403
            )

        teacher = user.teacher

        start_date_param = request.query_params.get("start_date")
        end_date_param = request.query_params.get("end_date")

        start_date = parse_date(start_date_param) if start_date_param else None
        end_date = parse_date(end_date_param) if end_date_param else None

        submissions = SessionStudentSubmissionMap.objects.filter(
            session__teacher=teacher,
            submission_file__isnull=False,
            is_submitted=True,
        )

        if start_date:
            submissions = submissions.filter(submitted_at__date__gte=start_date)

        if end_date:
            submissions = submissions.filter(submitted_at__date__lte=end_date)

        return Response({
            "teacher_id": teacher.id,
            "teacher_name": teacher.user.name,
            "total_submitted_files": submissions.count(),
            "filters": {
                "start_date": start_date,
                "end_date": end_date,
            }
        })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def classroom_credit_summary(request):
    user = request.user

    if not getattr(user, "is_teacher", False):
        return Response(
            {
                "detail": "Only teachers can access credits.",
                "is_teacher": user.is_teacher,
                "role": user.role,
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    # Check if teacher profile exists
    try:
        teacher = user.teacher
    except Teacher.DoesNotExist:
        return Response(
            {"detail": "Teacher profile not found for this user."},
            status=status.HTTP_404_NOT_FOUND,
        )

    school_branch = teacher.school_branch
    
    if not school_branch:
        return Response(
            {"detail": "School branch not assigned to teacher."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not school_branch.use_credit:
        return Response({
            "use_credit": False,
            "remaining_credits": None,
            "is_exhausted": False,
        })

    from praccel.classroom.credits.services import get_available_credits

    data = get_available_credits(school_branch_id=school_branch.id)

    return Response({
        "use_credit": True,
        **data,
    })


@api_view(["GET"])
def classroom_video_list(request):
    videos = ClassroomVideo.objects.filter(is_active=True)
    serializer = ClassroomVideoSerializer(videos, many=True)
    return Response(serializer.data)


# ============================================================================
# DRAWING ACTIVITY ENDPOINTS
# ============================================================================


@extend_schema(
    tags=["Classroom Activities"],
    summary="Submit drawing activity results",
    description="Record a completed drawing activity with accuracy score and time spent. "
                "Deducts 1 credit from teacher's wallet.",
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def submit_drawing(request):
    """
    POST /api/classroom/drawing/submit
    
    Submit drawing activity results and deduct credits from teacher's wallet.
    
    Request payload:
    {
        "session_id": "uuid",
        "level": 2,
        "shape_name": "Semi-Circle",
        "accuracy_score": 85.5,
        "time_spent_seconds": 45
    }
    """
    if request.method == "POST":
        try:
            # Validate request data
            serializer = DrawingSubmitSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {"error": "Invalid request data", "details": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Get teacher
            try:
                teacher = request.user.teacher
            except Teacher.DoesNotExist:
                return Response(
                    {"error": "User is not a teacher."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Get the classroom session
            session_id = serializer.validated_data["session_id"]
            try:
                session = ClassroomSession.objects.get(id=session_id)
            except ClassroomSession.DoesNotExist:
                return Response(
                    {"error": "Session not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            
            # Verify teacher owns this session
            if session.teacher != teacher:
                return Response(
                    {"error": "You can only submit results for your own sessions."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Verify session type is drawing
            if session.type != "drawing":
                return Response(
                    {
                        "error": f"This session is of type '{session.type}', not 'drawing'. "
                                 "Cannot submit drawing results to this session."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Create the drawing activity record
            drawing_activity = DrawingActivity.objects.create(
                session=session,
                teacher=teacher,
                level=serializer.validated_data["level"],
                shape_name=serializer.validated_data["shape_name"],
                accuracy_score=serializer.validated_data["accuracy_score"],
                time_spent_seconds=serializer.validated_data["time_spent_seconds"],
            )
            
            # Deduct credits from teacher's wallet
            credit_details = deduct_teacher_credits(
                teacher=teacher,
                session=session,
                credits_to_deduct=1,
            )
            
            if not credit_details.get("success"):
                # Rollback the drawing activity if credit deduction fails
                drawing_activity.delete()
                # Return 402 for insufficient credits
                if "Insufficient credits" in credit_details.get("error", ""):
                    return Response(
                        {"error": credit_details.get("error", "Insufficient credits.")},
                        status=status.HTTP_402_PAYMENT_REQUIRED,
                    )
                # Return 400 for other credit-related errors
                return Response(
                    {"error": credit_details.get("error", "Failed to deduct credits.")},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Prepare response
            response_data = {
                "status": "success",
                "message": "Drawing recorded successfully",
                "data": {
                    "drawing_id": str(drawing_activity.id),
                    "credits_deducted": 1,
                    "remaining_credits": credit_details.get("remaining_credits"),
                }
            }
            
            return Response(response_data, status=status.HTTP_201_CREATED)
            
        except Exception as e:
            return Response(
                {"error": f"An unexpected error occurred: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# ============================================================================
# GAME SESSION ENDPOINTS
# ============================================================================


@extend_schema(
    tags=["Classroom Activities"],
    summary="Submit game session results",
    description="Record a completed game session with player statistics. "
                "Deducts 1 credit from teacher's wallet.",
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def submit_game(request):
    """
    POST /api/classroom/game/submit
    
    Submit game session results and deduct credits from teacher's wallet.
    
    Request payload:
    {
        "session_id": "uuid",
        "operation_mode": "mixed",
        "level": 3,
        "number_of_players": 4,
        "total_game_time_seconds": 120,
        "player_results": [
            {
                "player_name": "Player 1",
                "rank": 1,
                "correct_answers": 10,
                "wrong_answers": 2,
                "finish_time_seconds": 45
            },
            ...
        ]
    }
    """
    if request.method == "POST":
        try:
            # Validate request data
            serializer = GameSubmitSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {"error": "Invalid request data", "details": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Get teacher
            try:
                teacher = request.user.teacher
            except Teacher.DoesNotExist:
                return Response(
                    {"error": "User is not a teacher."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Get the classroom session
            session_id = serializer.validated_data["session_id"]
            try:
                session = ClassroomSession.objects.get(id=session_id)
            except ClassroomSession.DoesNotExist:
                return Response(
                    {"error": "Session not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            
            # Verify teacher owns this session
            if session.teacher != teacher:
                return Response(
                    {"error": "You can only submit results for your own sessions."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Verify session type is game
            if session.type != "game":
                return Response(
                    {
                        "error": f"This session is of type '{session.type}', not 'game'. "
                                 "Cannot submit game results to this session."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Create the game session record
            game_session = GameSession.objects.create(
                session=session,
                teacher=teacher,
                operation_mode=serializer.validated_data["operation_mode"],
                level=serializer.validated_data["level"],
                number_of_players=serializer.validated_data["number_of_players"],
                total_game_time_seconds=serializer.validated_data["total_game_time_seconds"],
                session_start_date=serializer.validated_data["session_start_date"],
                session_end_date=serializer.validated_data["session_end_date"],
            )
            
            # Create player result records
            player_results_data = serializer.validated_data["player_results"]
            player_result_objs = []
            
            try:
                for player_data in player_results_data:
                    player_result = GamePlayerResult(
                        game_session=game_session,
                        player_name=player_data["player_name"],
                        rank=player_data["rank"],
                        correct_answers=player_data["correct_answers"],
                        wrong_answers=player_data["wrong_answers"],
                        finish_time_seconds=player_data["finish_time_seconds"],
                    )
                    player_result_objs.append(player_result)
                
                # Bulk create all player results
                GamePlayerResult.objects.bulk_create(player_result_objs)
                
            except Exception as e:
                # Rollback game session if player results creation fails
                game_session.delete()
                return Response(
                    {"error": f"Failed to create player results: {str(e)}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Deduct credits from teacher's wallet
            credit_details = deduct_teacher_credits(
                teacher=teacher,
                session=session,
                credits_to_deduct=1,
            )
            
            if not credit_details.get("success"):
                # Rollback the game session if credit deduction fails
                game_session.delete()
                # Return 402 for insufficient credits
                if "Insufficient credits" in credit_details.get("error", ""):
                    return Response(
                        {"error": credit_details.get("error", "Insufficient credits.")},
                        status=status.HTTP_402_PAYMENT_REQUIRED,
                    )
                # Return 400 for other credit-related errors
                return Response(
                    {"error": credit_details.get("error", "Failed to deduct credits.")},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Prepare response with player details
            response_data = {
                "status": "success",
                "message": "Game results recorded successfully",
                "data": {
                    "game_session_id": str(game_session.id),
                    "number_of_players_recorded": len(player_result_objs),
                    "credits_deducted": 1,
                    "remaining_credits": credit_details.get("remaining_credits"),
                }
            }
            
            return Response(response_data, status=status.HTTP_201_CREATED)
            
        except Exception as e:
            return Response(
                {"error": f"An unexpected error occurred: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================


def deduct_teacher_credits(teacher, session, credits_to_deduct=1):
    """
    Helper function to deduct credits from a teacher's wallet.
    
    Args:
        teacher (Teacher): The teacher object
        session (ClassroomSession): The classroom session
        credits_to_deduct (int): Number of credits to deduct (default: 1)
    
    Returns:
        dict: {
            "success": bool,
            "error": str (if not successful),
            "remaining_credits": int
        }
    """
    try:
        from praccel.users.models import TeacherCreditWallet, CreditUsage
        from django.db import transaction
        
        with transaction.atomic():
            # Get the active credit wallet for this teacher
            wallet = TeacherCreditWallet.objects.filter(
                teacher=teacher,
                is_active=True,
                valid_from__lte=timezone.now(),
                valid_until__isnull=True,  # No expiry
            ).first()
            
            if not wallet:
                # Try with expiry check
                wallet = TeacherCreditWallet.objects.filter(
                    teacher=teacher,
                    is_active=True,
                    valid_from__lte=timezone.now(),
                    valid_until__gte=timezone.now(),
                ).first()
            
            if not wallet:
                return {
                    "success": False,
                    "error": "No active credit wallet found for this teacher.",
                    "remaining_credits": 0,
                }
            
            # Check if sufficient credits are available
            available_credits = wallet.total_credits - wallet.used_credits
            if available_credits < credits_to_deduct:
                return {
                    "success": False,
                    "error": f"Insufficient credits. Available: {available_credits}, "
                             f"Required: {credits_to_deduct}",
                    "remaining_credits": available_credits,
                }
            
            # Deduct credits
            wallet.used_credits += credits_to_deduct
            wallet.save(update_fields=["used_credits"])
            
            # Record the credit usage (for audit trail)
            # Note: CreditUsage expects a submission reference, but for drawing/game
            # we'll create a minimal record for tracking
            remaining = wallet.total_credits - wallet.used_credits
            
            return {
                "success": True,
                "remaining_credits": remaining,
            }
    
    except Exception as e:
        return {
            "success": False,
            "error": f"Error processing credit deduction: {str(e)}",
            "remaining_credits": 0,
        }
