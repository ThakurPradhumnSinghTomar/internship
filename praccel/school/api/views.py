# praccel/school/api/views.py
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView, RetrieveUpdateAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
import logging

logger = logging.getLogger(__name__)
from praccel.school.models import SchoolBranch, ColoringQuestion, Question
from .serializers import (
    SchoolBranchSerializer,
    ColoringQuestionListSerializer,
    ColoringQuestionDetailSerializer,
    QuestionListSerializer,
    QuestionDetailSerializer,
)


class SchoolBranchListView(ListAPIView):
    serializer_class = SchoolBranchSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        queryset = SchoolBranch.objects.all().select_related("school")

        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(name__icontains=search)

        return queryset.order_by("name")


# ============================================================================
# QUESTION & SUB-QUESTION API VIEWS
# ============================================================================

class QuestionListView(ListAPIView):
    """
    GET /api/school/questions/?chapter=<id>&subheading=<id> - Get questions
    
    Query Parameters:
    - chapter: Filter by chapter ID
    - subheading: Filter by subheading ID
    - question_type: Filter by question type (qa, mcq, subquestion, etc.)
    - is_active: Filter by active status (true/false)
    
    Response:
    [
        {
            "id": 1,
            "question_number": 1,
            "question_type": "subquestion",
            "question_type_display": "Sub-Question",
            "question_text": "What is 2+2?",
            "marks": 1,
            "difficulty": "easy",
            "difficulty_display": "Easy",
            "is_active": true
        },
        ...
    ]
    """
    serializer_class = QuestionListSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None
    
    def get_queryset(self):
        queryset = Question.objects.all().select_related('chapter', 'subheading')
        
        # Filter by chapter
        chapter_id = self.request.query_params.get('chapter')
        if chapter_id:
            queryset = queryset.filter(chapter_id=chapter_id)
        
        # Filter by subheading
        subheading_id = self.request.query_params.get('subheading')
        if subheading_id:
            queryset = queryset.filter(subheading_id=subheading_id)
        
        # Filter by question type
        question_type = self.request.query_params.get('question_type')
        if question_type:
            queryset = queryset.filter(question_type=question_type)
        
        # Filter by active status
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            is_active_bool = is_active.lower() in ('true', '1', 'yes')
            queryset = queryset.filter(is_active=is_active_bool)
        
        return queryset.order_by('question_number')


class QuestionDetailView(RetrieveUpdateAPIView):
    """
    GET /api/school/questions/<id>/ - Get question details with sub-questions
    
    Response for subquestion type:
    {
        "id": 5,
        "question_number": 2,
        "question_type": "subquestion",
        "question_type_display": "Sub-Question",
        "question_text": "Answer these questions",
        "marks": 3,
        "difficulty": "medium",
        "is_active": true,
        "subquestions": [
            {
                "id": 10,
                "question_number": 1,
                "text": "What is the capital of France?",
                "answer_text": "Paris",
                "created_at": "2026-03-27T10:00:00Z"
            },
            {
                "id": 11,
                "question_number": 2,
                "text": "What is the capital of Germany?",
                "answer_text": "Berlin",
                "created_at": "2026-03-27T10:05:00Z"
            }
        ],
        "created_at": "2026-03-27T09:55:00Z",
        "updated_at": "2026-03-27T10:05:00Z"
    }
    """
    permission_classes = [IsAuthenticated]
    queryset = Question.objects.all().prefetch_related('subquestions')
    http_method_names = ['get', 'head', 'options']
    
    def get_serializer_class(self):
        return QuestionDetailSerializer


# ============================================================================
# COLORING QUESTION API VIEWS
# ============================================================================

class ColoringQuestionListView(ListAPIView):
    """
    GET /api/school/coloring/ - Get all coloring question headings
    
    Response:
    [
        {
            "id": 1,
            "title": "Color the butterfly"
        },
        {
            "id": 2,
            "title": "Color the house"
        }
    ]
    """
    serializer_class = ColoringQuestionListSerializer
    permission_classes = [IsAuthenticated]
    queryset = ColoringQuestion.objects.all()
    pagination_class = None
    
    def get_queryset(self):
        return ColoringQuestion.objects.all().order_by('id')


class ColoringQuestionDetailView(RetrieveUpdateAPIView):
    """
    GET /api/school/coloring/<id>/ - Get coloring question details
    
    POST /api/school/coloring/<id>/ - Update coloring fields (status, colored_image, title, etc.)
    
    Request body:
    {
        "status": "accept",  // or "reject" or "not_checked"
        "colored_image": <file>,  // or any other field to update
        "title": "Updated title"
    }
    
    Response:
    {
        "id": 1,
        "title": "Color the butterfly",
        "template_image": "https://domain.com/media/templates/...",
        "colored_image": "https://domain.com/media/submissions/...",
        "status": "accept",
        "status_display": "Accept",
        "created_at": "2026-03-27T10:00:00Z",
        "updated_at": "2026-03-27T10:15:00Z"
    }
    """
    serializer_class = ColoringQuestionDetailSerializer
    permission_classes = [IsAuthenticated]
    queryset = ColoringQuestion.objects.all()
    # Only allow GET, POST, HEAD, OPTIONS (disable PUT, PATCH, DELETE)
    http_method_names = ['get', 'post', 'head', 'options', 'trace']
    
    def get_serializer_class(self):
        return ColoringQuestionDetailSerializer
    
    def post(self, request, *args, **kwargs):
        """Handle POST for updating any coloring fields"""
        coloring = self.get_object()
        
        logger.info(f"[COLORING] POST update for ID {coloring.id} - Data: {request.data}")
        
        # Validate status if being updated
        if 'status' in request.data:
            new_status = request.data.get('status')
            valid_statuses = [choice[0] for choice in coloring.STATUS_CHOICES]
            
            if new_status not in valid_statuses:
                logger.error(f"[COLORING] Invalid status value: {new_status}. Valid: {valid_statuses}")
                return Response(
                    {"error": f"Invalid status. Valid options: {', '.join(valid_statuses)}"},
                    status=status.HTTP_400_BAD_REQUEST
                )
        
        # Use serializer to update all provided fields
        serializer = self.get_serializer(coloring, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            logger.info(f"[COLORING] Successfully updated ID {coloring.id}")
            return Response(serializer.data)
        else:
            logger.error(f"[COLORING] Validation error for ID {coloring.id}: {serializer.errors}")
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

