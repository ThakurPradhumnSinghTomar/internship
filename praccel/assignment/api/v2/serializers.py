from rest_framework import serializers

from praccel.assignment.api.serializers import ReadingContentWordsMappingSerializer
from praccel.assignment.models import (
    Assignment,
    SubmittedRecordings,
    QuizSubmission,
    ColoringSubmission,
    QuestionAttempt,
    QuizQuestion,
    ReadingContent,
    UserReadingProgress,
)


class AssignmentListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Assignment
        fields = ["id", "code", "type", "given_date", "standard", "status"]


class StudentRecordingSerializer(serializers.ModelSerializer):
    misspelled_words = serializers.SerializerMethodField()
    attempt_used = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(source="created", read_only=True)

    class Meta:
        model = SubmittedRecordings
        fields = [
            "id",
            "attempt_used",
            "assignment",
            "recording",
            "score",
            "audio_duration",
            "is_submitted",
            "created_at",
            "misspelled_words",
        ]

    def get_misspelled_words(self, obj):
        return ReadingContentWordsMappingSerializer(
            obj.misspelled_words.all(),
            many=True,
            context=self.context
        ).data

    def get_attempt_used(self, obj):
        student = self.context.get("student")
        if not student:
            return None

        return SubmittedRecordings.objects.filter(
            student=student,
            assignment=obj.assignment
        ).count()


# ========== Quiz & Coloring Submissions ==========



class QuestionAttemptSerializer(serializers.ModelSerializer):
    """Serializer for detailed question attempt data"""
    question_number = serializers.IntegerField(source="question.question_number", read_only=True)
    question_text = serializers.CharField(source="question.text", read_only=True)
    hint = serializers.CharField(source="question.hint", read_only=True)
    explanations = serializers.ListField(source="question.explanations", read_only=True)
    options = serializers.SerializerMethodField()
    
    class Meta:
        model = QuestionAttempt
        fields = [
            "id",
            "question_number",
            "question_text",
            "hint",
            "explanations",
            "options",
            "attempts",
            "hint_used",
            "first_selected_option",
            "final_selected_option",
            "score_awarded",
        ]
        read_only_fields = ["id", "question_number", "question_text", "hint", "explanations", "options"]

    def get_options(self, obj):
        """Return question options with text, explanation, image, and is_correct status"""
        options_data = []
        for option in obj.question.options.all().order_by("option_index"):
            image_url = None
            if option.image:
                request = self.context.get("request")
                image_url = request.build_absolute_uri(option.image.url) if request else option.image.url
            
            options_data.append({
                "option_index": option.option_index,
                "text": option.text,
                "explanation": option.explanation,
                "image": image_url,
                "is_correct": option.is_correct,
            })
        return options_data


class QuizSubmissionSerializer(serializers.ModelSerializer):
    """Serializer for quiz submissions by students"""
    student_name = serializers.CharField(source="student.user.get_full_name", read_only=True)
    reading_content_title = serializers.CharField(source="reading_content.title", read_only=True)
    question_attempts = QuestionAttemptSerializer(many=True, read_only=True)
    
    class Meta:
        model = QuizSubmission
        fields = [
            "id",
            "student_name",
            "reading_content_title",
            "score_percent",
            "question_attempts",
            "submitted_at",
        ]
        read_only_fields = ["id", "submitted_at", "question_attempts"]


class QuestionAttemptCreateSerializer(serializers.Serializer):
    """Serializer for creating a single question attempt"""
    question_id = serializers.IntegerField()
    attempts = serializers.IntegerField(min_value=1)
    hint_used = serializers.BooleanField(default=False)
    first_selected_option = serializers.IntegerField(required=False, allow_null=True)
    final_selected_option = serializers.IntegerField(required=False, allow_null=True)
    score_awarded = serializers.FloatField(min_value=0.0)

    def validate_question_id(self, value):
        """Verify question exists"""
        try:
            QuizQuestion.objects.get(id=value)
        except QuizQuestion.DoesNotExist:
            raise serializers.ValidationError(f"Question with id {value} does not exist")
        return value


class QuizSubmissionCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating quiz submissions with detailed question attempts"""
    question_attempts = QuestionAttemptCreateSerializer(many=True, write_only=True)
    quiz_status = serializers.ChoiceField(
        choices=["quiz_locked", "quiz_unlocked", "quiz_submitted"],
        required=False,
        allow_blank=False,
        help_text="Optional: Update the quiz status. No validation on transitions.",
    )
    
    class Meta:
        model = QuizSubmission
        fields = ["reading_content", "score_percent", "question_attempts", "quiz_status"]

    def validate_reading_content(self, value):
        """Verify reading_content exists and is associated with assignment"""
        assignment = self.context.get("assignment")
        if not assignment.reading_contents.filter(id=value.id).exists():
            raise serializers.ValidationError(
                f"Reading content {value.id} is not associated with this assignment"
            )
        return value

    def validate_question_attempts(self, value):
        """Validate that all attempts reference valid questions for the reading content"""
        if not value:
            raise serializers.ValidationError("At least one question attempt is required")
        return value

    def create(self, validated_data):
        """Create QuizSubmission and associated QuestionAttempt records, updating UserReadingProgress"""
        question_attempts_data = validated_data.pop("question_attempts")
        quiz_status = validated_data.pop("quiz_status", None)
        
        reading_content = validated_data.get("reading_content")
        student = self.context["request"].user.student
        assignment = self.context["assignment"]
        validated_data["student"] = student
        validated_data["assignment"] = assignment
        
        # Build submission_data JSON with complete question details for admin display
        submission_data_attempts = []
        for attempt_data in question_attempts_data:
            question = QuizQuestion.objects.get(id=attempt_data["question_id"])
            
            # Build options list with is_correct flag
            options_list = []
            for option in question.options.all().order_by("option_index"):
                options_list.append({
                    "option_index": option.option_index,
                    "text": option.text,
                    "explanation": option.explanation,
                    "is_correct": option.is_correct,
                })
            
            # Build question attempt data for submission_data
            submission_data_attempts.append({
                "question_id": question.id,
                "question_number": question.question_number,
                "question_text": question.text,
                "question_type": question.question_type,
                "hint": question.hint,
                "explanations": question.explanations if hasattr(question, 'explanations') else [],
                "final_selected_option": attempt_data.get("final_selected_option"),
                "first_selected_option": attempt_data.get("first_selected_option"),
                "attempts": attempt_data.get("attempts"),
                "hint_used": attempt_data.get("hint_used", False),
                "score_awarded": attempt_data.get("score_awarded"),
                "options": options_list,
            })
        
        validated_data["submission_data"] = {
            "question_attempts": submission_data_attempts
        }
        
        # Create the submission
        submission = super().create(validated_data)
        
        # Create question attempts
        for idx, attempt_data in enumerate(question_attempts_data):
            question = QuizQuestion.objects.get(id=attempt_data["question_id"])
            attempt_data.pop("question_id")  # Remove question_id, we have the object
            
            QuestionAttempt.objects.create(
                submission=submission,
                question=question,
                **attempt_data
            )
        
        # Update or create UserReadingProgress with new status
        if quiz_status:
            user_progress, created = UserReadingProgress.objects.get_or_create(
                user=student,
                assignment=assignment,
                reading_content=reading_content,
                defaults={
                    "quiz_status": quiz_status,
                    "coloring_status": "coloring_locked",  # Default if first time
                }
            )
            if not created:
                user_progress.quiz_status = quiz_status
                user_progress.quiz_submitted_at = submission.submitted_at
                user_progress.quiz_submission_data = submission.submission_data
                user_progress.save()
        else:
            # Even if no status provided, create/update UserReadingProgress with submission recorded
            user_progress, created = UserReadingProgress.objects.get_or_create(
                user=student,
                assignment=assignment,
                reading_content=reading_content,
                defaults={
                    "quiz_status": "quiz_submitted",
                    "quiz_submitted_at": submission.submitted_at,
                    "quiz_submission_data": submission.submission_data,
                    "coloring_status": "coloring_locked",
                }
            )
            if not created:
                user_progress.quiz_status = "quiz_submitted"
                user_progress.quiz_submitted_at = submission.submitted_at
                user_progress.quiz_submission_data = submission.submission_data
                user_progress.save()
        
        return submission


class ColoringSubmissionSerializer(serializers.ModelSerializer):
    """Serializer for coloring submissions by students"""
    student_name = serializers.CharField(source="student.user.get_full_name", read_only=True)
    reading_content_title = serializers.CharField(source="reading_content.title", read_only=True)
    submitted_coloring_image_url = serializers.SerializerMethodField()
    
    class Meta:
        model = ColoringSubmission
        fields = [
            "id",
            "student_name",
            "reading_content_title",
            "submitted_coloring_image_url",
            "submitted_at",
        ]
        read_only_fields = ["id", "submitted_at"]

    def get_submitted_coloring_image_url(self, obj):
        if obj.colored_image:
            return obj.colored_image.url
        return None


class ColoringSubmissionCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating coloring submissions"""
    coloring_status = serializers.ChoiceField(
        choices=["coloring_locked", "coloring_unlocked", "coloring_submitted"],
        required=False,
        allow_blank=False,
        help_text="Optional: Update the coloring status. No validation on transitions.",
    )
    
    class Meta:
        model = ColoringSubmission
        fields = ["reading_content", "colored_image", "coloring_status"]

    def create(self, validated_data):
        """Create coloring submission and update UserReadingProgress with status & image"""
        coloring_status = validated_data.pop("coloring_status", None)
        
        reading_content = validated_data.get("reading_content")
        colored_image = validated_data.get("colored_image")
        student = self.context["request"].user.student
        assignment = self.context["assignment"]
        validated_data["student"] = student
        validated_data["assignment"] = assignment
        
        # Create the submission first
        submission = super().create(validated_data)
        
        # Update or create UserReadingProgress with new status and image reference
        if coloring_status:
            user_progress, created = UserReadingProgress.objects.get_or_create(
                user=student,
                assignment=assignment,
                reading_content=reading_content,
                defaults={
                    "coloring_status": coloring_status,
                    "quiz_status": "quiz_locked",  # Default if first time
                }
            )
            if not created:
                user_progress.coloring_status = coloring_status
                user_progress.coloring_submitted_at = submission.submitted_at
                user_progress.coloring_submission_data = {
                    "colored_image": colored_image.name if colored_image else None
                }
                user_progress.save()
        else:
            # Even if no status provided, create/update UserReadingProgress with submission recorded
            user_progress, created = UserReadingProgress.objects.get_or_create(
                user=student,
                assignment=assignment,
                reading_content=reading_content,
                defaults={
                    "coloring_status": "coloring_submitted",
                    "coloring_submitted_at": submission.submitted_at,
                    "coloring_submission_data": {
                        "colored_image": colored_image.name if colored_image else None
                    },
                    "quiz_status": "quiz_locked",
                }
            )
            if not created:
                user_progress.coloring_status = "coloring_submitted"
                user_progress.coloring_submitted_at = submission.submitted_at
                user_progress.coloring_submission_data = {
                    "colored_image": colored_image.name if colored_image else None
                }
                user_progress.save()
        
        return submission
