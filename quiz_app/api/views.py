"""API views to create, list, retrieve, update and delete quizzes."""

import logging

from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from quiz_app.api.permissions import IsQuizOwner
from quiz_app.api.serializers import QuizCreatedSerializer, QuizCreateSerializer, QuizSerializer
from quiz_app.models import Quiz
from quiz_app.utils import QuizGenerationError, create_quiz_from_url

logger = logging.getLogger(__name__)


class QuizListCreateView(generics.ListCreateAPIView):
    """List the user's quizzes or generate a new quiz from a YouTube URL."""

    serializer_class = QuizSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """Return only the quizzes of the authenticated user."""
        return Quiz.objects.filter(owner=self.request.user).prefetch_related("questions")

    def create(self, request, *args, **kwargs):
        """Validate the URL, run the AI pipeline and return the new quiz."""
        input_serializer = QuizCreateSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        video_url = input_serializer.validated_data["url"]
        try:
            quiz = create_quiz_from_url(request.user, video_url)
        except QuizGenerationError as error:
            logger.exception("Quiz generation failed for %s", video_url)
            return Response({"detail": str(error)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response(QuizCreatedSerializer(quiz).data, status=status.HTTP_201_CREATED)


class QuizDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, partially update or delete a single quiz of the user."""

    queryset = Quiz.objects.prefetch_related("questions")
    serializer_class = QuizSerializer
    permission_classes = [IsAuthenticated, IsQuizOwner]
    http_method_names = ["get", "patch", "delete", "head", "options"]
