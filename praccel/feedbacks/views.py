from django.shortcuts import render

# views.py
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from django.db.models import Count, Q

from .models import HelpfulFeedback
from .serializers import HelpfulFeedbackSerializer
from praccel.assignment.models import ReadingContent, ReadingContentMeaningMapping


class HelpfulFeedbackAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = HelpfulFeedbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        target_type = serializer.validated_data["target_type"]
        target_id = serializer.validated_data["target_id"]
        is_helpful = serializer.validated_data["is_helpful"]

        if target_type == "reading_content":
            target = ReadingContent.objects.filter(id=target_id).first()
            if not target:
                return Response({"detail": "ReadingContent not found"}, status=404)

            feedback, created = HelpfulFeedback.objects.get_or_create(
                user=user,
                reading_content=target,
                defaults={"is_helpful": is_helpful},
            )

        else:  # meaning
            target = ReadingContentMeaningMapping.objects.filter(id=target_id).first()
            if not target:
                return Response({"detail": "Meaning not found"}, status=404)

            feedback, created = HelpfulFeedback.objects.get_or_create(
                user=user,
                meaning_mapping=target,
                defaults={"is_helpful": is_helpful},
            )

        # Toggle logic
        if not created:
            if feedback.is_helpful == is_helpful:
                feedback.delete()  # user clicked same option again
                user_state = None
            else:
                feedback.is_helpful = is_helpful
                feedback.save()
                user_state = is_helpful
        else:
            user_state = is_helpful

        # Count updated stats
        filters = {}
        if target_type == "reading_content":
            filters["reading_content"] = target
        else:
            filters["meaning_mapping"] = target

        helpful_count = HelpfulFeedback.objects.filter(
            **filters, is_helpful=True
        ).count()

        not_helpful_count = HelpfulFeedback.objects.filter(
            **filters, is_helpful=False
        ).count()

        return Response(
            {
                "helpful": helpful_count,
                "not_helpful": not_helpful_count,
                "user_feedback": user_state,
            },
            status=status.HTTP_200_OK,
        )
