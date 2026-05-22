# praccel/school/api/serializers.py
from rest_framework import serializers
from rest_framework.fields import SerializerMethodField

from praccel.school.models import (
    SchoolBranch,
    Section,
    Textbook,
    TextbookChapter,
    ColoringQuestion,
    Question,
    SubQuestion,
)
from praccel.users.api.serializers import StudentSerializer


class TextbookChapterSerializer(serializers.ModelSerializer):
    type_display = serializers.CharField(source="get_type_display", read_only=True)

    class Meta:
        model = TextbookChapter
        fields = ("id", "title", "type", "type_display", "sequence_number")


class TextbookSerializer(serializers.ModelSerializer):
    chapters = TextbookChapterSerializer(many=True, read_only=True)

    class Meta:
        model = Textbook
        fields = ("id", "name", "chapters")


class SectionSerializer(serializers.ModelSerializer):
    standard_section = serializers.CharField()
    students = SerializerMethodField(source="get_students")
    textbook = TextbookSerializer(read_only=True)

    def get_students(self, obj):
        section_students = obj.section_students.filter(is_paused=False)

        # Get analytics data from context
        reading_analytics = self.context.get("reading_analytics", {})
        start_date = self.context.get("start_date")
        end_date = self.context.get("end_date")

        # Attach analytics data to each student
        for student in section_students:
            analytics = reading_analytics.get(student.id, {})

            # Set analytics attributes on student object
            student.classroom_avg_score = analytics.get("classroom_avg_score", 0)
            student.difficult_words_classroom = analytics.get(
                "difficult_words_classroom", ""
            )
            student.difficult_word_count_classroom = analytics.get(
                "difficult_word_count_classroom", 0
            )

            student.first_attempt_avg_score = analytics.get(
                "first_attempt_avg_score", 0
            )
            student.last_attempt_avg_score = analytics.get("last_attempt_avg_score", 0)
            student.assignment_overall_avg_score = analytics.get(
                "assignment_overall_avg_score", 0
            )
            student.improved_words = analytics.get("improved_words", "")
            student.improved_word_count = analytics.get("improved_word_count", 0)
            student.difficult_words_assignment = analytics.get(
                "difficult_words_assignment", ""
            )
            student.difficult_word_count_assignment = analytics.get(
                "difficult_word_count_assignment", 0
            )

            # Calculate individual average score using existing method
            try:
                student.individual_avg_score = round(
                    student.get_avg_score(start_date=start_date, end_date=end_date), 2
                )
            except (ValueError, AttributeError):
                student.individual_avg_score = 0.0

        return StudentSerializer(section_students, many=True, context=self.context).data

    class Meta:
        model = Section
        fields = ("standard_section", "students", "textbook")


class SchoolBranchSerializer(serializers.ModelSerializer):
    school_name = serializers.CharField(source="school.name", read_only=True)

    class Meta:
        model = SchoolBranch
        fields = ["id", "name", "school_name"]

# ============================================================================
# QUESTION SERIALIZERS (including SubQuestion types)
# ============================================================================

class SubQuestionSerializer(serializers.ModelSerializer):
    """Serializer for sub-questions within a parent question"""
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


class QuestionListSerializer(serializers.ModelSerializer):
    """Serializer for listing questions (basic info)"""
    question_type_display = serializers.CharField(source='get_question_type_display', read_only=True)
    difficulty_display = serializers.CharField(source='get_difficulty_display', read_only=True)
    
    class Meta:
        model = Question
        fields = [
            'id',
            'question_number',
            'question_type',
            'question_type_display',
            'question_text',
            'marks',
            'difficulty',
            'difficulty_display',
            'is_active',
        ]
        read_only_fields = ['id', 'question_type_display', 'difficulty_display']


class QuestionDetailSerializer(serializers.ModelSerializer):
    """Serializer for retrieving full question details including sub-questions"""
    question_type_display = serializers.CharField(source='get_question_type_display', read_only=True)
    difficulty_display = serializers.CharField(source='get_difficulty_display', read_only=True)
    subquestions = SubQuestionSerializer(many=True, read_only=True)
    
    class Meta:
        model = Question
        fields = [
            'id',
            'question_number',
            'question_type',
            'question_type_display',
            'question_text',
            'question_text_linebreak',
            'question_audio',
            'answer_text',
            'answer_text_linebreak',
            'answer_audio',
            'explanation',
            'marks',
            'difficulty',
            'difficulty_display',
            'is_active',
            'hint',
            'hint_image',
            'subquestions',  # NEW: Sub-questions for "subquestion" type
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id', 
            'question_type_display', 
            'difficulty_display',
            'subquestions',
            'created_at',
            'updated_at',
        ]

# ============================================================================
# COLORING QUESTION SERIALIZERS
# ============================================================================

class ColoringQuestionListSerializer(serializers.ModelSerializer):
    """Serializer for listing coloring questions (headings only)"""
    
    class Meta:
        model = ColoringQuestion
        fields = ['id', 'title']


class ColoringQuestionDetailSerializer(serializers.ModelSerializer):
    """Serializer for retrieving and updating coloring questions"""
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = ColoringQuestion
        fields = [
            'id', 
            'title', 
            'template_image', 
            'colored_image', 
            'status', 
            'status_display',
            'created_at',
            'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'status_display']
    
    def create(self, validated_data):
        return ColoringQuestion.objects.create(**validated_data)
    
    def update(self, instance, validated_data):
        # If colored_image is being submitted, overwrite the previous one
        if 'colored_image' in validated_data:
            instance.colored_image = validated_data['colored_image']
            instance.status = 'not_checked'  # Reset status when new submission
        
        for attr, value in validated_data.items():
            if attr != 'colored_image':
                setattr(instance, attr, value)
        
        instance.save()
        return instance