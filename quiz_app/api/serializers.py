"""Serializers for quizzes, questions and quiz creation requests."""

from rest_framework import serializers

from quiz_app.models import Question, Quiz
from quiz_app.utils import build_video_url, extract_video_id


class QuestionSerializer(serializers.ModelSerializer):
    """Question representation used in quiz list and detail responses."""

    class Meta:
        model = Question
        fields = ["id", "question_title", "question_options", "answer"]


class QuestionWithTimestampsSerializer(QuestionSerializer):
    """Question representation including timestamps (quiz creation response)."""

    class Meta(QuestionSerializer.Meta):
        fields = QuestionSerializer.Meta.fields + ["created_at", "updated_at"]


class QuizSerializer(serializers.ModelSerializer):
    """Quiz representation; only title and description are writable."""

    questions = QuestionSerializer(many=True, read_only=True)

    class Meta:
        model = Quiz
        fields = [
            "id", "title", "description", "created_at",
            "updated_at", "video_url", "questions",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "video_url"]


class QuizCreatedSerializer(QuizSerializer):
    """Response serializer for a newly created quiz."""

    questions = QuestionWithTimestampsSerializer(many=True, read_only=True)


class QuizCreateSerializer(serializers.Serializer):
    """Validate the YouTube URL submitted to create a quiz."""

    url = serializers.URLField(max_length=500)

    def validate_url(self, value):
        """Accept only YouTube video URLs and normalize them."""
        video_id = extract_video_id(value)
        if video_id is None:
            raise serializers.ValidationError("Please provide a valid YouTube video URL.")
        return build_video_url(video_id)
