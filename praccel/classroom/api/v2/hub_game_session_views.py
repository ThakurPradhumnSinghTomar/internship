"""
Classroom Hub: Game Session Views
Independent from Classroom Basics GameSession views
Endpoints: /api/v2/hub/game-session/*
"""
import logging
from django.utils.timezone import now
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from praccel.classroom.models import HubGameSession
from praccel.classroom.api.v2.hub_game_session_serializers import (
    HubGameSessionCreateSerializer,
    HubGameSessionUpdateSerializer,
    HubGameSessionDetailSerializer,
    HubGameSessionListSerializer,
)
from praccel.school.models import Section
from praccel.users.models import Teacher

logger = logging.getLogger(__name__)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_hub_game_session(request):
    """
    Create a new game session for Classroom Hub.
    Endpoint: POST /api/v2/hub/game-session/create/
    
    Payload example:
    {
      "standard": "5",
      "section_id": 102,
      "game_mode": "+",
      "difficulty": 1
    }
    
    Response:
    {
      "status": "success",
      "session_id": 123,
      "message": "Math tournament session created successfully"
    }
    """
    try:
        serializer = HubGameSessionCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid data", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        section_id = serializer.validated_data["section_id"]
        game_mode = serializer.validated_data["game_mode"]
        difficulty = serializer.validated_data["difficulty"]
        standard = serializer.validated_data["standard"]

        # Get the user's teacher profile
        try:
            teacher = request.user.teacher
        except Teacher.DoesNotExist:
            return Response(
                {"error": "User is not a teacher"},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Get the section
        try:
            section = Section.objects.get(id=section_id)
        except Section.DoesNotExist:
            return Response(
                {"error": f"Section with id {section_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Create the hub game session
        game_session = HubGameSession.objects.create(
            teacher=teacher,
            section=section,
            standard=standard,
            game_mode=game_mode,
            difficulty=difficulty,
            status="active",
            participants=[],
            session_data={
                "rounds_played": 0,
                "total_participants": 0,
                "results_summary": [],
                "round_history": [],
            }
        )

        return Response(
            {
                "status": "success",
                "session_id": game_session.id,
                "message": "Hub game session created successfully",
            },
            status=status.HTTP_201_CREATED,
        )

    except Exception as e:
        logger.error(f"Error creating hub game session: {str(e)}")
        return Response(
            {"error": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_hub_game_session(request, session_id):
    """
    Update a hub game session with results.
    Endpoint: PATCH /api/v2/hub/game-session/{session_id}/update/
    
    Payload example:
    {
      "status": "completed",
      "end_time": "2026-04-02T10:15:00Z",
      "total_duration": 450,
      "participants": [101, 102, 103, 104],
      "session_data": {
        "rounds_played": 3,
        "total_participants": 4,
        "results_summary": [...],
        "round_history": [...]
      }
    }
    """
    try:
        # Get the game session
        try:
            game_session = HubGameSession.objects.get(id=session_id)
        except HubGameSession.DoesNotExist:
            return Response(
                {"error": f"Game session {session_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Verify teacher owns this session
        if game_session.teacher != request.user.teacher:
            return Response(
                {"error": "You don't have permission to update this session"},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = HubGameSessionUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid data", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Update fields
        if "status" in serializer.validated_data:
            game_session.status = serializer.validated_data["status"]

        if "end_time" in serializer.validated_data:
            game_session.end_time = serializer.validated_data["end_time"]

        if "total_duration" in serializer.validated_data:
            game_session.total_duration = serializer.validated_data["total_duration"]

        if "participants" in serializer.validated_data:
            game_session.participants = serializer.validated_data["participants"]

        if "session_data" in serializer.validated_data:
            # Merge or overwrite session data
            new_data = serializer.validated_data["session_data"]
            if game_session.session_data:
                # Recursive merge
                game_session.session_data.update(new_data)
            else:
                game_session.session_data = new_data

        game_session.save()

        # Return updated session
        response_serializer = HubGameSessionDetailSerializer(game_session)
        return Response(
            {
                "status": "success",
                "message": "Hub game session updated successfully",
                "data": response_serializer.data,
            },
            status=status.HTTP_200_OK,
        )

    except Exception as e:
        logger.error(f"Error updating hub game session: {str(e)}")
        return Response(
            {"error": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def hub_game_session_history(request):
    """
    List hub game sessions for Classroom Hub.
    Endpoint: GET /api/v2/hub/game-session/history/
    
    Query parameters:
    - section_id: filter by section (optional)
    - status: filter by status (active, completed, abandoned) (optional)
    - limit: number of sessions to return (default 20, max 100)
    - offset: pagination offset (default 0)
    """
    try:
        # Get teacher
        try:
            teacher = request.user.teacher
        except:
            return Response(
                {"error": "User is not a teacher"},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Start with teacher's sessions
        queryset = HubGameSession.objects.filter(teacher=teacher).select_related("section")

        # Filter by section_id if provided
        section_id = request.query_params.get("section_id")
        if section_id:
            try:
                section_id = int(section_id)
                queryset = queryset.filter(section_id=section_id)
            except (ValueError, TypeError):
                return Response(
                    {"error": "Invalid section_id parameter"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # Filter by status if provided
        status_filter = request.query_params.get("status")
        if status_filter:
            if status_filter not in ["active", "completed", "abandoned"]:
                return Response(
                    {"error": "Invalid status. Must be one of: active, completed, abandoned"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(status=status_filter)

        # Pagination
        try:
            limit = int(request.query_params.get("limit", 20))
            offset = int(request.query_params.get("offset", 0))
            limit = min(limit, 100)  # Cap limit at 100
        except (ValueError, TypeError):
            return Response(
                {"error": "Invalid limit or offset parameters"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Order by most recent
        queryset = queryset.order_by("-created_at")
        total_count = queryset.count()

        # Apply pagination
        sessions = queryset[offset : offset + limit]

        serializer = HubGameSessionListSerializer(sessions, many=True)
        return Response(
            {
                "status": "success",
                "data": serializer.data,
                "pagination": {
                    "total": total_count,
                    "limit": limit,
                    "offset": offset,
                    "returned": len(sessions),
                },
            },
            status=status.HTTP_200_OK,
        )

    except Exception as e:
        logger.error(f"Error fetching hub game sessions: {str(e)}")
        return Response(
            {"error": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_hub_game_session_detail(request, session_id):
    """
    Get detailed information about a hub game session.
    Endpoint: GET /api/v2/hub/game-session/{session_id}/
    """
    try:
        try:
            game_session = HubGameSession.objects.select_related(
                "section", "teacher"
            ).get(id=session_id)
        except HubGameSession.DoesNotExist:
            return Response(
                {"error": f"Game session {session_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Verify teacher or admin can access
        if game_session.teacher != request.user.teacher and not request.user.is_staff:
            return Response(
                {"error": "You don't have permission to view this session"},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = HubGameSessionDetailSerializer(game_session)
        return Response(
            {"status": "success", "data": serializer.data},
            status=status.HTTP_200_OK,
        )

    except Exception as e:
        logger.error(f"Error fetching hub game session detail: {str(e)}")
        return Response(
            {"error": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
