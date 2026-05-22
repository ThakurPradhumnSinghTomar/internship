from rest_framework import serializers

from praccel.student_tracking.models import StudentActivity


class StudentActivitySerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentActivity
        fields = "__all__"
