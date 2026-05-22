import json
import logging

import redis
from django.conf import settings
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from praccel.student_tracking.models import StudentActivity
from praccel.student_tracking.serializer import StudentActivitySerializer

logger = logging.getLogger(__name__)

# Establish a connection to Redis
try:
    # Use from_url() to connect with a URL string
    redis_instance = redis.StrictRedis.from_url(
        settings.REDIS_URL,
        decode_responses=True,  # Decode responses from bytes to utf-8 strings
    )
    redis_instance.ping()
    print("Connected to Redis successfully!")
except (redis.exceptions.ConnectionError, ValueError) as e:
    # Added ValueError to catch potential URL parsing errors
    print(f"Could not connect to Redis: {e}")
    redis_instance = None


class ActivityTrackerView(APIView):
    """
    Receives a batch of student activity events and pushes them to a Redis list
    for asynchronous processing.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if not redis_instance:
            return Response(
                {"error": "Backend storage service is unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        events = request.data
        if not isinstance(events, list) or not events:
            return Response(
                {"error": "Request body must be a non-empty list of events."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Use a Redis pipeline for efficiency when pushing multiple items
        try:
            with redis_instance.pipeline() as pipe:
                for event in events:
                    # Default values
                    event.setdefault("platform", "web")
                    event.setdefault("feature", None)  # frontend must send this
                    pipe.rpush("activity_events", json.dumps(event))
                pipe.execute()
        except redis.exceptions.RedisError as e:
            # Redis is unavailable or misconfigured (e.g. RDB snapshot failure).
            # Log the error but return a graceful response so the client is not
            # shown a 500.
            logger.error("Redis pipeline error while tracking activity: %s", e)
            return Response(
                {"error": "Activity tracking temporarily unavailable. Please try again later."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # Return 202 Accepted: The server has accepted the request for processing,
        # but the processing has not been completed.
        return Response(
            {"status": "Events accepted", "detail": "ok"},
            status=status.HTTP_202_ACCEPTED,
        )


class ShowActivity(generics.ListCreateAPIView):
    queryset = StudentActivity.objects.all()
    serializer_class = StudentActivitySerializer
