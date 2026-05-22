from django.db.models import Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.generics import CreateAPIView, ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.filters import SearchFilter
from rest_framework.views import Response

from praccel.assignment.serializers import ReadingQuestionListSerializer

from .models import ReadingQuestion, ReadingQuestionFeedback
from .serializers import ReadingQuestionCreateSerializer

from rest_framework.pagination import PageNumberPagination


class StandardResultsPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50


class ReadingQuestionCreateAPIView(CreateAPIView):
    queryset = ReadingQuestion.objects.all()
    serializer_class = ReadingQuestionCreateSerializer
    permission_classes = [IsAuthenticated]


class ReadingQuestionListAPIView(ListAPIView):
    serializer_class = ReadingQuestionListSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = StandardResultsPagination
    filter_backends = [SearchFilter]
    search_fields = ["question"]

    def get_queryset(self):
        user = self.request.user

        queryset = (
            ReadingQuestion.objects
            .select_related("reading_content", "asked_by")
            .select_related("answer")
            .filter(
                Q(is_answered=True) | Q(asked_by=user)
            )
            .order_by("-created")
        )

        reading_content_id = self.request.query_params.get("reading_content")
        is_answered = self.request.query_params.get("is_answered")

        if reading_content_id:
            queryset = queryset.filter(reading_content_id=reading_content_id)

        if is_answered in ("true", "false"):
            queryset = queryset.filter(is_answered=is_answered == "true")

        return queryset


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def reading_question_feedback(request, question_id):
    is_helpful = request.data.get("is_helpful")

    if is_helpful not in (True, False):
        return Response({"detail": "Invalid value"}, status=400)

    feedback, created = ReadingQuestionFeedback.objects.get_or_create(
        user=request.user,
        question_id=question_id,
        defaults={"is_helpful": is_helpful},
    )

    if not created:
        if feedback.is_helpful == is_helpful:
            feedback.delete()
            user_state = None
        else:
            feedback.is_helpful = is_helpful
            feedback.save()
            user_state = is_helpful
    else:
        user_state = is_helpful

    likes = ReadingQuestionFeedback.objects.filter(
        question_id=question_id, is_helpful=True
    ).count()

    dislikes = ReadingQuestionFeedback.objects.filter(
        question_id=question_id, is_helpful=False
    ).count()

    return Response(
        {
            "helpful": likes,
            "not_helpful": dislikes,
            "user_feedback": user_state,
        }
    )

