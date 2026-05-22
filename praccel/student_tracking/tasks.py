import json

from celery import shared_task
# 1. CHANGE THIS IMPORT
from django.contrib.auth import get_user_model
from django.utils.dateparse import parse_datetime

from praccel.users.models import SubscriptionFeature

from .models import StudentActivity
from .views import redis_instance  # Import the configured redis instance

# 2. GET THE CORRECT USER MODEL
User = get_user_model()


@shared_task
def process_activity_events():
    """
    A periodic task that drains the activity_events list from Redis
    and bulk-inserts the data into the Postgres database.
    """
    if not redis_instance:
        return "Redis is not available. Skipping task."

    # Atomically get all events and clear the list in one transaction
    # This prevents a race condition where new events arrive while processing.
    pipe = redis_instance.pipeline()
    pipe.lrange("activity_events", 0, -1)
    pipe.delete("activity_events")
    json_events = pipe.execute()[0]

    if not json_events:
        return "No events to process."

    activities_to_create = []
    user_cache = {}  # A simple cache to avoid repeated DB lookups for users

    for event_str in json_events:
        try:
            event = json.loads(event_str)
            user_id = event.get("user_id")

            # Cache user objects to reduce database queries
            if user_id not in user_cache:
                try:
                    # 3. This line now works correctly because `User` refers to your custom model ✅
                    user_cache[user_id] = User.objects.get(pk=user_id)
                except User.DoesNotExist:
                    continue  # Skip if user doesn't exist

            # checking the feature with SubscriptionFeature table ***
            feature_obj = None
            feature_key = event.get("feature")
            if feature_key:
                try:
                    feature_obj = SubscriptionFeature.objects.get(key=feature_key)
                except SubscriptionFeature.DoesNotExist:
                    feature_obj = None  # Feature might be invalid

            # Create a model instance in memory (not yet saved to DB)
            activities_to_create.append(
                StudentActivity(
                    user=user_cache[user_id],
                    event_type=event.get("event_type"),
                    timestamp=parse_datetime(event.get("timestamp")),
                    details=event.get("details", {}),
                    platform=event.get("platform", "web"),
                    feature=feature_obj,
                )
            )
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            # Log the bad event data but continue processing others
            print(f"Skipping malformed event: {event_str}, Error: {e}")

    # Use bulk_create for a single, efficient database insert operation
    if activities_to_create:
        for a in activities_to_create:
            print(a.user, a.feature, a.event_type, a.platform, a.timestamp)

        StudentActivity.objects.bulk_create(activities_to_create)

    return f"Processed {len(activities_to_create)} events."
