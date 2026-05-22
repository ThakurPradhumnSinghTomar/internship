from rest_framework import serializers

from praccel.assignment.api.serializers import *
from praccel.assignment.models import ReadingContent
from praccel.school.models import (
    Textbook,
    TextbookChapter,
    ChapterHeading,
    ChapterSubheading,
    Question,
    SubQuestion,
    Option,
    MatchLeft,
    MatchRight,
    MatchAnswer,
    QuestionAnswerImage,
    QuestionAnswerVideo,
    QuestionImage,
    GridRow,
    GridCell,
)
from praccel.users.models import Section, Standard, Student, User

from .models import (
    ClassroomSession,
    ClassroomVideo,
    SessionStudentSubmissionMap,
    DrawingActivity,
    GameSession,
    GamePlayerResult,
    DrawingAnimation,
    GameVehicle,
    VehicleVariant,
)
from praccel.users.models import CreditWallet


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "name"]


class StudentSerializer(serializers.ModelSerializer):
    user = UserSerializer()

    class Meta:
        model = Student
        fields = [
            "id",
            "user",
        ]


class ReadingContentSerializer(serializers.ModelSerializer):
    words = WordContentSerializer(many=True)
    expert_audio = serializers.SerializerMethodField()
    expert_name = serializers.SerializerMethodField()
    content_images = ReadingContentImagesSerializer(many=True, read_only=True)
    meanings = ReadingContentMeaningMappingSerializer(
        source="meaning_mappings", many=True, read_only=True
    )

    def _get_section_expert(self, request):
        if hasattr(request.user, "student"):
            return (
                request.user.student.section.expert
                if request.user.student.section
                else None
            )
        elif hasattr(request.user, "teacher"):
            # For teachers, get the section from the context
            section = self.context.get("section")
            return section.expert if section else None
        return None

    def get_expert_audio(self, obj):
        request = self.context.get("request")
        if not request:
            return None

        section_expert = self._get_section_expert(request)
        if section_expert:
            reading_audio = obj.expert_audios.filter(expert=section_expert).first()
            if reading_audio:
                return ReadingContentAudioSerializer(reading_audio).data["expert_audio"]

        # Fallback to default audio if section expert audio not found
        default_audio = obj.expert_audios.filter(default=True).first()
        if default_audio:
            return ReadingContentAudioSerializer(default_audio).data["expert_audio"]

        return None

    def get_expert_name(self, obj):
        request = self.context.get("request")
        if not request:
            return None

        section_expert = self._get_section_expert(request)
        if section_expert:
            reading_audio = obj.expert_audios.filter(expert=section_expert).first()
            if reading_audio:
                return reading_audio.expert.expert_name

        # Fallback to default audio's expert if section expert not found
        default_audio = obj.expert_audios.filter(default=True).first()
        if default_audio:
            return default_audio.expert.expert_name

        return None

    class Meta:
        model = ReadingContent
        fields = [
            "id",
            "title",
            "content",
            "line_breaks",
            "bold_word_indices",
            "lp_word_indices",
            "hp_word_indices",
            "page_number",
            "expert_audio",
            "expert_name",
            "sequence_number",
            "words",
            "content_images",
            "meanings",
        ]


class CreateSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ClassroomSession
        fields = [
            "section",
            "standard",
            "reading_standard",
            "teacher",
            "type",
            "textbook_chapter",
            "textbook",
        ]


class SessionSubmittedRecordingsSerializer(serializers.ModelSerializer):
    misspelled_words = serializers.SerializerMethodField()
    recording = serializers.SerializerMethodField()  # Change to SerializerMethodField

    def get_recording(self, obj):
        """Safely return recording URL or None if file doesn't exist"""
        try:
            if obj.submission_file and hasattr(obj.submission_file, "url"):
                return obj.submission_file.url
        except Exception as e:
            print(f"Error accessing file: {e}")
        return None

    def get_misspelled_words(self, obj):
        return ReadingContentWordsMappingSerializer(
            obj.misspelled_words.all(), many=True, context=self.context
        ).data

    class Meta:
        model = SessionStudentSubmissionMap
        fields = [
            "id",
            "reading_content",
            "session",
            "content",
            "student",
            "recording",
            "is_submitted",
            "misspelled_words",
            "review",
            "score",
        ]
        read_only_fields = ["id", "content"]


class TextbookChapterSerializer(serializers.ModelSerializer):
    class Meta:
        model = TextbookChapter
        fields = ["id", "title", "type", "sequence_number"]


class StandardSimpleSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = Standard
        fields = "__all__"

    def get_name(self, obj):
        return str(obj.name)  # converts integer to string


class TextbookSerializer(serializers.ModelSerializer):
    standard = StandardSimpleSerializer(read_only=True)
    chapters = TextbookChapterSerializer(many=True, read_only=True)

    class Meta:
        model = Textbook
        fields = ["id", "name", "standard", "chapters"]
        depth = 1


class CreditWalletSerializer(serializers.ModelSerializer):

    class Meta:
        model = CreditWallet
        fields = [
            "id",
            "total_credits",
            "used_credits",
            "remaining_credits",
            "valid_from",
            "valid_until",
            "is_active",
        ]


class ClassroomVideoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ClassroomVideo
        fields = [
            "id",
            "title",
            "description",
            "order",
            "youtube_link",
        ]

# ============================================================================
# TEXTBOOK Q&A SYSTEM SERIALIZERS
# ============================================================================


class OptionSerializer(serializers.ModelSerializer):
    """Options for MCQ and True/False questions."""

    class Meta:
        model = Option
        fields = ["id", "option_number", "option_text", "is_correct", "order"]


class QuestionAnswerImageSerializer(serializers.ModelSerializer):
    """Answer explanation images (multiple per question)."""
    image = serializers.SerializerMethodField()

    class Meta:
        model = QuestionAnswerImage
        fields = ["id", "order", "image", "alt_text"]

    def get_image(self, obj):
        request = self.context.get("request")
        if obj.image:
            return request.build_absolute_uri(obj.image.url) if request else obj.image.url
        return None


class QuestionAnswerVideoSerializer(serializers.ModelSerializer):
    """Answer explanation videos (multiple per question)."""
    video = serializers.SerializerMethodField()
    video_type_display = serializers.CharField(source="get_video_type_display", read_only=True)

    class Meta:
        model = QuestionAnswerVideo
        fields = ["id", "order", "video", "video_type", "video_type_display", "title", "description"]

    def get_video(self, obj):
        request = self.context.get("request")
        if obj.video:
            return request.build_absolute_uri(obj.video.url) if request else obj.video.url
        return None


class QuestionImageSerializer(serializers.ModelSerializer):
    """Question images (multiple per question)."""
    image = serializers.SerializerMethodField()

    class Meta:
        model = QuestionImage
        fields = ["id", "order", "image", "alt_text"]

    def get_image(self, obj):
        request = self.context.get("request")
        if obj.image:
            return request.build_absolute_uri(obj.image.url) if request else obj.image.url
        return None


class MatchLeftSerializer(serializers.ModelSerializer):
    """Left-column items for Match the Following questions."""
    image = serializers.SerializerMethodField()

    class Meta:
        model = MatchLeft
        fields = ["id", "item_number", "item_text", "image", "order"]

    def get_image(self, obj):
        request = self.context.get("request")
        if obj.image:
            return request.build_absolute_uri(obj.image.url) if request else obj.image.url
        return None


class MatchRightSerializer(serializers.ModelSerializer):
    """Right-column items for Match the Following questions."""
    image = serializers.SerializerMethodField()

    class Meta:
        model = MatchRight
        fields = ["id", "item_number", "item_text", "image", "order"]

    def get_image(self, obj):
        request = self.context.get("request")
        if obj.image:
            return request.build_absolute_uri(obj.image.url) if request else obj.image.url
        return None


class MatchAnswerSerializer(serializers.ModelSerializer):
    """Correct left↔right pairs for Match the Following questions."""
    left_item = MatchLeftSerializer(read_only=True)
    right_item = MatchRightSerializer(read_only=True)
    image = serializers.SerializerMethodField()

    class Meta:
        model = MatchAnswer
        fields = ["id", "pair_number", "left_item", "right_item", "image"]

    def get_image(self, obj):
        request = self.context.get("request")
        if obj.image:
            return request.build_absolute_uri(obj.image.url) if request else obj.image.url
        return None


class GridCellSerializer(serializers.ModelSerializer):
    """Cell within a Grid Row (with text, image, audio, and reveal options).
    
    Validates:
    - column_number must be >= 1
    - At least one of text, image, or audio must be provided
    """
    image = serializers.SerializerMethodField()
    audio = serializers.SerializerMethodField()

    class Meta:
        model = GridCell
        fields = [
            "id",
            "column_number",
            "text",
            "image",
            "audio",
            "underline_text",
            "hidden_text",
            "reveal_underline",
            "reveal_circle",
        ]

    def validate_column_number(self, value):
        """Validate column_number is >= 1."""
        if value < 1:
            raise serializers.ValidationError(
                "Column number must be >= 1"
            )
        return value

    def validate(self, data):
        """Validate at least one content type is provided."""
        text = data.get("text", "")
        image = data.get("image")
        audio = data.get("audio")
        
        if not text and not image and not audio:
            raise serializers.ValidationError(
                "At least one of text, image, or audio must be provided"
            )
        return data

    def get_image(self, obj):
        """Build absolute URI for image if request context is available."""
        request = self.context.get("request")
        if obj.image:
            return request.build_absolute_uri(obj.image.url) if request else obj.image.url
        return None

    def get_audio(self, obj):
        """Build absolute URI for audio if request context is available."""
        request = self.context.get("request")
        if obj.audio:
            return request.build_absolute_uri(obj.audio.url) if request else obj.audio.url
        return None


class GridRowSerializer(serializers.ModelSerializer):
    """Rows for Grid Type questions (with nested cells).
    
    Validates:
    - row_order must be >= 1
    - At least one cell must be present
    """
    cells = GridCellSerializer(many=True, read_only=True)

    class Meta:
        model = GridRow
        fields = ["id", "row_order", "heading", "cells"]

    def validate_row_order(self, value):
        """Validate row_order is >= 1."""
        if value < 1:
            raise serializers.ValidationError(
                "Row order must be >= 1"
            )
        return value


class SubQuestionSerializer(serializers.ModelSerializer):
    """Serializer for sub-questions within a parent question of type 'subquestion'."""
    
    class Meta:
        model = SubQuestion
        fields = [
            'id',
            'question_number',
            'text',
            'answer_text',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']


class QuestionSerializer(serializers.ModelSerializer):
    """
    Full question serializer.
    All child type fields are always present; empty lists/null for irrelevant types
    keeps the response shape predictable for the frontend.
    """
    question_type_display = serializers.CharField(
        source="get_question_type_display", read_only=True
    )
    difficulty_display = serializers.CharField(
        source="get_difficulty_display", read_only=True
    )
    question_audio = serializers.SerializerMethodField()
    answer_audio = serializers.SerializerMethodField()
    hint_image = serializers.SerializerMethodField()
    options = OptionSerializer(many=True, read_only=True)
    images = QuestionImageSerializer(many=True, read_only=True)
    answer_images = QuestionAnswerImageSerializer(many=True, read_only=True)
    answer_videos = QuestionAnswerVideoSerializer(many=True, read_only=True)
    match_left_items = MatchLeftSerializer(many=True, read_only=True)
    match_right_items = MatchRightSerializer(many=True, read_only=True)
    match_answers = MatchAnswerSerializer(many=True, read_only=True)
    grid_rows = GridRowSerializer(many=True, read_only=True)
    subquestions = SubQuestionSerializer(many=True, read_only=True)

    class Meta:
        model = Question
        fields = [
            "id",
            "question_number",
            "question_type",
            "question_type_display",
            "question_text",
            "question_text_linebreak",
            "question_audio",
            "images",
            "answer_text",
            "answer_text_linebreak",
            "answer_audio",
            "marks",
            "difficulty",
            "difficulty_display",
            "hint",
            "hint_image",
            "is_active",
            "explanation",
            # type-specific child data
            "options",           # mcq, tf
            "match_left_items",  # match
            "match_right_items", # match
            "match_answers",     # match
            "answer_images",     # image_exp
            "answer_videos",     # answer videos
            "grid_rows",         # grid
            "images",            # multiple question images
            "subquestions",      # subquestion type
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_hint_image(self, obj):
        request = self.context.get("request")
        if obj.hint_image:
            return request.build_absolute_uri(obj.hint_image.url) if request else obj.hint_image.url
        return None

    def get_question_audio(self, obj):
        request = self.context.get("request")
        if obj.question_audio:
            return request.build_absolute_uri(obj.question_audio.url) if request else obj.question_audio.url
        return None

    def get_answer_audio(self, obj):
        request = self.context.get("request")
        if obj.answer_audio:
            return request.build_absolute_uri(obj.answer_audio.url) if request else obj.answer_audio.url
        return None


class ChapterSubheadingSerializer(serializers.ModelSerializer):
    """Subheading with its nested questions."""
    questions = QuestionSerializer(many=True, read_only=True)
    question_count = serializers.SerializerMethodField()
    image = serializers.SerializerMethodField()

    class Meta:
        model = ChapterSubheading
        fields = [
            "id",
            "order",
            "title",
            "image",
            "options",
            "is_active",
            "grid_type",
            "question_count",
            "questions",
        ]

    def get_question_count(self, obj):
        # Use len() on the prefetched queryset — avoids an extra COUNT(*) per row
        return len(obj.questions.all())

    def get_image(self, obj):
        request = self.context.get("request")
        if obj.image:
            return request.build_absolute_uri(obj.image.url) if request else obj.image.url
        return None


class ChapterHeadingSerializer(serializers.ModelSerializer):
    """Heading with its nested subheadings (and their questions)."""
    subheadings = ChapterSubheadingSerializer(many=True, read_only=True)
    question_count = serializers.SerializerMethodField()

    class Meta:
        model = ChapterHeading
        fields = [
            "id",
            "order",
            "title",
            "question_count",
            "subheadings",
        ]

    def get_question_count(self, obj):
        # Use len() on the prefetched subheading queryset — avoids extra COUNT(*) per row
        return sum(len(sub.questions.all()) for sub in obj.subheadings.all())


class TextbookChapterDetailSerializer(serializers.ModelSerializer):
    """Extended chapter serializer with full Q&A hierarchy."""
    headings = ChapterHeadingSerializer(many=True, read_only=True)

    class Meta:
        model = TextbookChapter
        fields = [
            "id",
            "title",
            "type",
            "sequence_number",
            "headings",
        ]


# ============================================================================
# DRAWING ACTIVITY SERIALIZERS
# ============================================================================


class DrawingSubmitSerializer(serializers.Serializer):
    """
    Serializer for submitting drawing activity results.
    Used in POST /api/classroom/drawing/submit
    """
    session_id = serializers.IntegerField(required=True, min_value=1)
    level = serializers.IntegerField(required=True, min_value=1)
    shape_name = serializers.CharField(required=True, max_length=100)
    accuracy_score = serializers.FloatField(required=True, min_value=0, max_value=100)
    time_spent_seconds = serializers.IntegerField(required=True, min_value=0)

    def validate_session_id(self, value):
        """Validate that the session exists."""
        try:
            ClassroomSession.objects.get(id=value)
        except ClassroomSession.DoesNotExist:
            raise serializers.ValidationError("Session not found.")
        return value


class DrawingActivitySerializer(serializers.ModelSerializer):
    """Serializer for displaying drawing activity records."""
    class Meta:
        model = DrawingActivity
        fields = [
            "id",
            "session",
            "level",
            "shape_name",
            "accuracy_score",
            "time_spent_seconds",
            "completed_at",
        ]
        read_only_fields = ["id", "completed_at"]


# ============================================================================
# GAME SESSION AND PLAYER RESULT SERIALIZERS
# ============================================================================


class GamePlayerResultSerializer(serializers.Serializer):
    """
    Nested serializer for individual player results within a game submission.
    Part of the request payload in POST /api/classroom/game/submit
    """
    player_name = serializers.CharField(required=True, max_length=150)
    rank = serializers.IntegerField(required=True, min_value=1)
    correct_answers = serializers.IntegerField(required=True, min_value=0)
    wrong_answers = serializers.IntegerField(required=True, min_value=0)
    finish_time_seconds = serializers.IntegerField(required=True, min_value=0)


class GameSubmitSerializer(serializers.Serializer):
    """
    Serializer for submitting game session results.
    Used in POST /api/classroom/game/submit
    """
    session_id = serializers.IntegerField(required=True, min_value=1)
    operation_mode = serializers.ChoiceField(
        required=True,
        choices=["+", "-", "x", "÷", "mixed"]
    )
    level = serializers.IntegerField(required=True, min_value=1)
    number_of_players = serializers.IntegerField(required=True, min_value=1)
    total_game_time_seconds = serializers.IntegerField(required=True, min_value=0)
    session_start_date = serializers.DateTimeField(required=True)
    session_end_date = serializers.DateTimeField(required=True)
    player_results = GamePlayerResultSerializer(many=True, required=True, min_length=1)

    def validate_session_id(self, value):
        """Validate that the session exists."""
        try:
            ClassroomSession.objects.get(id=value)
        except ClassroomSession.DoesNotExist:
            raise serializers.ValidationError("Session not found.")
        return value

    def validate_number_of_players(self, value):
        """Validate that number of players matches the player_results length."""
        if hasattr(self, 'initial_data') and 'player_results' in self.initial_data:
            if value != len(self.initial_data['player_results']):
                raise serializers.ValidationError(
                    f"number_of_players ({value}) must match the count of player_results "
                    f"({len(self.initial_data['player_results'])})"
                )
        return value

    def validate_player_results(self, value):
        """Validate player results have unique names and sequential ranks."""
        if not value:
            raise serializers.ValidationError("At least one player result is required.")
        
        player_names = [p['player_name'] for p in value]
        if len(player_names) != len(set(player_names)):
            raise serializers.ValidationError("Duplicate player names are not allowed.")
        
        ranks = [p['rank'] for p in value]
        expected_ranks = sorted(range(1, len(value) + 1))
        if sorted(ranks) != expected_ranks:
            raise serializers.ValidationError(
                f"Player ranks must be sequential from 1 to {len(value)}."
            )
        
        return value


class GamePlayerResultDetailSerializer(serializers.ModelSerializer):
    """Serializer for displaying individual player results."""
    class Meta:
        model = GamePlayerResult
        fields = [
            "id",
            "player_name",
            "rank",
            "correct_answers",
            "wrong_answers",
            "finish_time_seconds",
        ]
        read_only_fields = ["id"]


class GameSessionSerializer(serializers.ModelSerializer):
    """Serializer for displaying game session records with player results."""
    player_results = GamePlayerResultDetailSerializer(many=True, read_only=True)

    class Meta:
        model = GameSession
        fields = [
            "id",
            "session",
            "operation_mode",
            "level",
            "number_of_players",
            "total_game_time_seconds",
            "session_start_date",
            "session_end_date",
            "player_results",
            "completed_at",
        ]
        read_only_fields = ["id", "completed_at"]


class DrawingAnimationSerializer(serializers.ModelSerializer):
    """Serializer for drawing animation variants."""
    
    class Meta:
        from .models import DrawingAnimation
        model = DrawingAnimation
        fields = [
            "id",
            "shape_key",
            "variant_name",
            "animation_type",
            "asset_url",
            "asset_duration_seconds",
            "is_active",
            "min_score",
            "max_score",
            "sequence_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class DrawingAnimationListSerializer(serializers.Serializer):
    """Serializer for listing animations by shape (API response format)."""
    
    shape = serializers.CharField()
    animations = serializers.SerializerMethodField()
    total_variants = serializers.SerializerMethodField()
    
    def get_animations(self, obj):
        """Extract and format animation list from queryset."""
        if isinstance(obj, list):
            return DrawingAnimationSerializer(obj, many=True).data
        return []
    
    def get_total_variants(self, obj):
        """Count total animation variants."""
        if isinstance(obj, list):
            return len(obj)
        return 0


# ============================================================================
# GAME ASSETS SERIALIZERS (GameVehicle & VehicleVariant)
# ============================================================================


class VehicleVariantSerializer(serializers.ModelSerializer):
    """Serializer for vehicle variants (colors, styles)."""
    
    class Meta:
        model = VehicleVariant
        fields = [
            "id",
            "variant_name",
            "image_url",
            "thumbnail_url",
            "is_active",
        ]
        read_only_fields = ["id"]


class GameVehicleSerializer(serializers.ModelSerializer):
    """Serializer for game vehicles with nested variants."""
    
    variants = VehicleVariantSerializer(many=True, read_only=True)
    
    class Meta:
        model = GameVehicle
        fields = [
            "id",
            "operation_mode",
            "display_name",
            "base_rotation",
            "variants",
            "is_active",
        ]
        read_only_fields = ["id"]


class GameAssetsListSerializer(serializers.Serializer):
    """
    Serializer for the game assets list API response.
    Returns all vehicles with their variants, optionally filtered by mode.
    """
    
    def to_representation(self, instance):
        """Format the response as a list of vehicles with variants."""
        return GameVehicleSerializer(instance, many=True).data