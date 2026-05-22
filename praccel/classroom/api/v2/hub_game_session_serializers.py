"""
Classroom Hub: Game Session Serializers
Independent from Classroom Basics GameSession serializers
"""
from rest_framework import serializers
from praccel.classroom.models import HubGameSession
from praccel.school.models import Section
from praccel.users.models import Teacher


class HubGameSessionCreateSerializer(serializers.Serializer):
    """
    Serializer for creating a new hub game session.
    Endpoint: POST /api/v2/hub/game-session/create/
    """
    standard = serializers.CharField(required=True, max_length=50)
    section_id = serializers.IntegerField(required=True, min_value=1)
    game_mode = serializers.ChoiceField(
        required=True,
        choices=["+", "-", "x", "÷", "mixed"]
    )
    difficulty = serializers.IntegerField(required=True, min_value=1, max_value=10)

    def validate_section_id(self, value):
        """Validate that the section exists."""
        try:
            Section.objects.get(id=value)
        except Section.DoesNotExist:
            raise serializers.ValidationError("Section not found.")
        return value

    def validate_standard(self, value):
        """Validate that the standard is valid."""
        if not value.strip():
            raise serializers.ValidationError("Standard cannot be empty.")
        return value


class HubGameSessionUpdateSerializer(serializers.Serializer):
    """
    Serializer for updating hub game session with results.
    Endpoint: PATCH /api/v2/hub/game-session/{session_id}/update/
    """
    status = serializers.ChoiceField(
        required=False,
        choices=["active", "completed", "abandoned"]
    )
    end_time = serializers.DateTimeField(required=False, allow_null=True)
    total_duration = serializers.IntegerField(required=False, min_value=0)
    participants = serializers.JSONField(required=False)  # Changed to JSONField to support objects
    session_data = serializers.JSONField(required=False)

    def validate_session_data(self, value):
        """Validate that session_data has required structure."""
        if value:
            if not isinstance(value, dict):
                raise serializers.ValidationError("session_data must be a dictionary.")
        return value


class HubGameSessionDetailSerializer(serializers.ModelSerializer):
    """
    Serializer for displaying hub game session details.
    """
    game_mode_display = serializers.SerializerMethodField()
    teacher_name = serializers.SerializerMethodField()
    section_name = serializers.SerializerMethodField()

    def get_game_mode_display(self, obj):
        """Return game mode display name."""
        return obj.get_game_mode_display()

    def get_teacher_name(self, obj):
        """Return teacher name."""
        return obj.teacher.user.get_full_name() or obj.teacher.user.username

    def get_section_name(self, obj):
        """Return section name."""
        return obj.section.name

    class Meta:
        model = HubGameSession
        fields = [
            "id",
            "teacher",
            "teacher_name",
            "section_name",
            "standard",
            "game_mode",
            "game_mode_display",
            "difficulty",
            "status",
            "participants",
            "start_time",
            "end_time",
            "total_duration",
            "session_data",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "teacher", "created_at", "updated_at"]


class HubGameSessionListSerializer(serializers.ModelSerializer):
    """
    Serializer for listing hub game sessions (summary view).
    """
    game_mode_display = serializers.SerializerMethodField()
    teacher_name = serializers.SerializerMethodField()
    num_participants = serializers.SerializerMethodField()

    def get_game_mode_display(self, obj):
        """Return game mode display name."""
        return obj.get_game_mode_display()

    def get_teacher_name(self, obj):
        """Return teacher name."""
        return obj.teacher.user.get_full_name() or obj.teacher.user.username

    def get_num_participants(self, obj):
        """Return number of participants."""
        return len(obj.participants) if obj.participants else 0

    class Meta:
        model = HubGameSession
        fields = [
            "id",
            "teacher_name",
            "section",
            "standard",
            "game_mode",
            "game_mode_display",
            "difficulty",
            "status",
            "num_participants",
            "start_time",
            "end_time",
            "total_duration",
            "created_at",
        ]
