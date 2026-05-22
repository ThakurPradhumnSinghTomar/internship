# serializers.py
from rest_framework import serializers


class HelpfulFeedbackSerializer(serializers.Serializer):
    target_type = serializers.ChoiceField(choices=["reading_content", "meaning"])
    target_id = serializers.IntegerField()
    is_helpful = serializers.BooleanField()
