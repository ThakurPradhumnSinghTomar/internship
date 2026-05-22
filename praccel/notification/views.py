# notifications/views.py
from rest_framework.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from django.contrib.auth import get_user_model

from praccel.notification.fcm import notify_user_all_devices

from .models import Notification, NotificationGroup, NotificationLog
from .serializers import GroupNotificationSerializer, NotificationGroupDetailSerializer, NotificationGroupSerializer, NotificationLogSerializer, NotificationSerializer

User = get_user_model()


class NotificationListView(generics.ListAPIView):
    """
    GET /api/notifications/
    Return all notifications for the logged-in user.
    Supports optional query ?is_read=true/false
    """

    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        queryset = Notification.objects.filter(user=user).order_by("-created_at")

        # Optional filtering by read status
        is_read = self.request.query_params.get("is_read")
        if is_read is not None:
            queryset = queryset.filter(is_read=is_read.lower() == "true")

        return queryset


class MarkNotificationReadView(APIView):
    """
    PATCH /api/notifications/<id>/mark-read/
    Marks a single notification as read.
    """

    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, id):
        notification = get_object_or_404(Notification, id=id, user=request.user)
        if not notification.is_read:
            notification.is_read = True
            notification.save()
        return Response(
            {"message": "Notification marked as read."}, status=status.HTTP_200_OK
        )


class MarkAllNotificationsReadView(APIView):
    """
    PATCH /api/notifications/mark-all-read/
    Marks all notifications for the logged-in user as read.
    """

    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request):
        updated_count = Notification.objects.filter(
            user=request.user, is_read=False
        ).update(is_read=True)
        return Response({"message": f"{updated_count} notifications marked as read."})


class NotificationGroupListCreateView(generics.ListCreateAPIView):
    queryset = NotificationGroup.objects.all().order_by("name")
    serializer_class = NotificationGroupSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def perform_create(self, serializer):
        # custom validation to avoid duplicate names
        name = serializer.validated_data.get("name")
        if NotificationGroup.objects.filter(name__iexact=name).exists():
            raise ValidationError({"name": "Group with this name already exists."})
        serializer.save()


class AddUsersToGroupView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, group_id):
        user_ids = request.data.get("user_ids", [])

        if not isinstance(user_ids, list):
            return Response(
                {"error": "user_ids must be a list"},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            group = NotificationGroup.objects.get(id=group_id)
        except NotificationGroup.DoesNotExist:
            return Response(
                {"error": "Group not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        users = User.objects.filter(id__in=user_ids)
        group.users.add(*users)

        return Response(
            {
                "status": "success",
                "message": "Users added to group",
                "added_count": users.count(),
            },
            status=status.HTTP_200_OK
        )


class RemoveUsersFromGroupView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, group_id):
        user_ids = request.data.get("user_ids", [])

        if not isinstance(user_ids, list):
            return Response(
                {"error": "user_ids must be a list"},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            group = NotificationGroup.objects.get(id=group_id)
        except NotificationGroup.DoesNotExist:
            return Response(
                {"error": "Group not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        users = User.objects.filter(id__in=user_ids)
        group.users.remove(*users)

        return Response(
            {
                "status": "success",
                "message": "Users removed from group",
                "removed_count": users.count(),
            },
            status=status.HTTP_200_OK
        )


class NotificationGroupDetailView(generics.RetrieveDestroyAPIView):
    queryset = (
        NotificationGroup.objects
        .all()
        .prefetch_related(
            "users__student__school_branch",
            "users__teacher__school_branch",
        )
    )
    serializer_class = NotificationGroupDetailSerializer
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = "id"

    def perform_destroy(self, instance):
        # add any custom logic here if needed (logging, checks, etc.)
        instance.delete()


class SendGroupNotificationView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, group_id):
        serializer = GroupNotificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        title = serializer.validated_data["title"]
        body = serializer.validated_data["body"]
        data = serializer.validated_data.get("data", {})

        group = get_object_or_404(NotificationGroup, id=group_id)

        # Save in NotificationLog
        NotificationLog.objects.create(
            title=title,
            body=body,
            group=group,
            sent_by=request.user,
        )

        # Notify all users in group
        for user in group.users.all():
            notify_user_all_devices(
                user,
                title=title,
                body=body,
                data=data,
            )

        return Response(
            {"message": "Notification sent to group successfully"},
            status=status.HTTP_200_OK
        )


class NotificationLogsView(generics.ListAPIView):
    serializer_class = NotificationLogSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = (
            NotificationLog.objects
            .select_related("group", "sent_by")
            .order_by("-sent_at")
        )

        user_id = self.request.query_params.get("user_id")

        if user_id:
            if not user_id.isdigit():
                raise ValidationError({"user_id": "Must be an integer."})
            queryset = queryset.filter(sent_by_id=user_id)

        return queryset

