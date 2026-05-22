# notifications/serializers.py
from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Notification, NotificationGroup, NotificationLog

User = get_user_model()


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "title", "type", "message", "is_read", "created_at"]


class NotificationGroupSerializer(serializers.ModelSerializer):
    user_count = serializers.IntegerField(source="users.count", read_only=True)

    class Meta:
        model = NotificationGroup
        fields = ["id", "name", "user_count"]


class GroupUserSerializer(serializers.ModelSerializer):
    school_branch = serializers.SerializerMethodField()
    user_type = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "name",
            "school_branch",
            "user_type",
        ]

    def get_school_branch(self, obj):
        # Use related teacher/student objects if they exist
        if hasattr(obj, "teacher") and obj.teacher and obj.teacher.school_branch:
            return obj.teacher.school_branch.name
        if hasattr(obj, "student") and obj.student and obj.student.school_branch:
            return obj.student.school_branch.name
        return None

    def get_user_type(self, obj):
        # Uses your @property user_type in User model
        return obj.user_type


class NotificationGroupDetailSerializer(serializers.ModelSerializer):
    users = GroupUserSerializer(many=True, read_only=True)

    class Meta:
        model = NotificationGroup
        fields = ["id", "name", "users"]


class GroupNotificationSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    body = serializers.CharField()
    data = serializers.DictField(required=False)


class NotificationLogSerializer(serializers.ModelSerializer):
    group_name = serializers.CharField(source="group.name", read_only=True)
    sent_by_username = serializers.CharField(source="sent_by.username", read_only=True)

    class Meta:
        model = NotificationLog
        fields = [
            "id",
            "title",
            "body",
            "group",
            "group_name",
            "sent_at",
            "sent_by",
            "sent_by_username",
        ]
