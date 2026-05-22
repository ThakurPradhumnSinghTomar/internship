# praccel/users/api/serializers.py
from dj_rest_auth.serializers import LoginSerializer, UserDetailsSerializer
from django.contrib.auth import get_user_model
from rest_framework import serializers

from praccel.users.models import (
    PreloadedProfileImage,
    Student,
    Subscription,
    Teacher,
    TeacherCreditWallet,
    UserPreferences,
    UserSubscription,
)

User = get_user_model()


class PreloadedProfileImageSerializer(serializers.ModelSerializer):
    """Read-only serializer for users to view available profile images"""
    class Meta:
        model = PreloadedProfileImage
        fields = ("id", "image", "display_name", "sequence_order")
        read_only_fields = ("id", "image", "display_name", "sequence_order")


class PreloadedProfileImageAdminSerializer(serializers.ModelSerializer):
    """Admin serializer for managing preloaded profile images"""
    class Meta:
        model = PreloadedProfileImage
        fields = ("id", "image", "display_name", "sequence_order", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")


class UserLoginSerializer(LoginSerializer):
    email = None


class UserSerializer(UserDetailsSerializer):
    user_type = serializers.CharField()
    school = serializers.CharField()
    roll_no = serializers.CharField()
    student_id = serializers.CharField()
    standard_section = serializers.ListField(read_only=True)
    max_allowed_attempt_counts = serializers.IntegerField(source="max_attempts")
    textbook_model_reading = serializers.BooleanField()
    profile_image = PreloadedProfileImageSerializer(read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "name",
            "user_type",
            "school",
            "roll_no",
            "student_id",
            "standard_section",
            "max_allowed_attempt_counts",
            "textbook_model_reading",
            "enable_timed_transcript_highlight",
            "profile_image",
        )
        read_only_fields = ("email", "user_type", "max_allowed_attempt_counts", "profile_image")


class StudentSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField()
    avg_score = serializers.FloatField()
    individual_avg_score = serializers.FloatField(read_only=True, required=False)

    # Classroom Reading Fields
    classroom_avg_score = serializers.FloatField(read_only=True, required=False)
    difficult_words_classroom = serializers.CharField(read_only=True, required=False)
    difficult_word_count_classroom = serializers.IntegerField(
        read_only=True, required=False
    )

    # Assignment Reading Fields
    first_attempt_avg_score = serializers.FloatField(read_only=True, required=False)
    last_attempt_avg_score = serializers.FloatField(read_only=True, required=False)
    assignment_overall_avg_score = serializers.FloatField(
        read_only=True, required=False
    )
    improved_words = serializers.CharField(read_only=True, required=False)
    improved_word_count = serializers.IntegerField(read_only=True, required=False)
    difficult_words_assignment = serializers.CharField(read_only=True, required=False)
    difficult_word_count_assignment = serializers.IntegerField(
        read_only=True, required=False
    )

    class Meta:
        model = Student
        fields = (
            "id",
            "user_id",
            "roll_no",
            "student_name",
            "school",
            "school_branch",
            "standard",
            "section",
            "avg_score",
            "individual_avg_score",
            # Classroom Reading Table Fields
            "classroom_avg_score",
            "difficult_words_classroom",
            "difficult_word_count_classroom",
            # Assignment Reading Table Fields
            "first_attempt_avg_score",
            "last_attempt_avg_score",
            "assignment_overall_avg_score",
            "improved_words",
            "improved_word_count",
            "difficult_words_assignment",
            "difficult_word_count_assignment",
        )
        read_only_fields = ("id",)


class TeacherSerializer(serializers.ModelSerializer):
    class Meta:
        model = Teacher
        fields = (
            "school",
            "school_branch",
        )


class SubscriptionSerializer(serializers.ModelSerializer):
    # features = serializers.SlugRelatedField(
    #     many=True,
    #     read_only=True,
    #     slug_field="name"  # or "key" if you want keys
    # )

    class Meta:
        model = Subscription
        fields = [
            "id",
            "name",
            "description",
            "subscription_type",
            "price",
            "duration_days",
            "feature_list",
            "recommanded",
        ]


class UserSubscriptionSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    subscription = SubscriptionSerializer(read_only=True)
    start_date = serializers.DateTimeField(format="%d %b %Y %I:%M %p", read_only=True)
    end_date = serializers.DateTimeField(format="%d %b %Y %I:%M %p", read_only=True)
    duration_text = serializers.SerializerMethodField()

    def get_duration_text(self, obj):
        if not obj.total_duration_days:
            return None

        days = obj.total_duration_days
        approx_months = round(days / 30)

        return f"{days} days ({approx_months} month approx)"

    class Meta:
        model = UserSubscription
        fields = [
            "id",
            "username",
            "subscription",
            "status",
            "start_date",
            "end_date",
            "total_duration_days",
            "duration_text"
        ]


class UserListSerializer(serializers.ModelSerializer):
    school_branch = serializers.SerializerMethodField()
    standard = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "name",
            "user_type",
            "is_textbook_help_user",
            "school_branch",
            "standard",
        ]

    def get_user_type(self, obj):
        if obj.is_staff:
            return "staff"
        if obj.is_student:
            return "student"
        if obj.is_teacher:
            return "teacher"
        return "other"

    def get_school_branch(self, obj):
        if obj.is_student and hasattr(obj, "student"):
            return obj.student.school_branch.name
        if obj.is_teacher and hasattr(obj, "teacher"):
            return obj.teacher.school_branch.name
        return None

    def get_standard(self, obj):
        if obj.is_student and hasattr(obj, "student"):
            return obj.student.standard.name
        return None


class TeacherCreditSerializer(serializers.ModelSerializer):
    remaining_credits = serializers.IntegerField(read_only=True)

    class Meta:
        model = TeacherCreditWallet
        fields = [
            "id",
            "total_credits",
            "used_credits",
            "remaining_credits",
            "valid_from",
            "valid_until",
            "is_active",
            "updated_at",
        ]


class UserPreferencesSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserPreferences
        fields = [
            "id",
            "show_kannada_meanings",
            "show_marathi_meanings",
            "show_urdu_meanings",
            "show_hindi_meanings",
        ]
        read_only_fields = ["id"]

