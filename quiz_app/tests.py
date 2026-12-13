"""Tests for the quiz endpoints and the quiz generation helpers."""

import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from quiz_app.models import Quiz
from quiz_app.utils import QuizGenerationError, extract_video_id, parse_quiz_json

PASSWORD = "Secret123"
VIDEO_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def build_ai_quiz():
    """Return a valid quiz dict like the one Gemini produces."""
    options = ["A", "B", "C", "D"]
    questions = [
        {"question_title": f"Question {index}", "question_options": options, "answer": "A"}
        for index in range(10)
    ]
    return {"title": "Quiz", "description": "Description", "questions": questions}


class QuizApiTests(APITestCase):
    """Tests for creating, listing, updating and deleting quizzes."""

    def setUp(self):
        """Create two users and log in the first one."""
        self.user = User.objects.create_user("owner", "owner@example.com", PASSWORD)
        self.other = User.objects.create_user("other", "other@example.com", PASSWORD)
        payload = {"username": "owner", "password": PASSWORD}
        self.client.post(reverse("login"), payload, format="json")

    def create_quiz(self, owner):
        """Create a quiz directly in the database."""
        return Quiz.objects.create(owner=owner, title="T", description="D", video_url=VIDEO_URL)

    @patch("quiz_app.utils.request_quiz_from_gemini")
    @patch("quiz_app.utils.transcribe_video", return_value="Transcript text")
    def test_create_quiz_from_youtube_url(self, mock_transcribe, mock_gemini):
        """A valid YouTube URL produces a quiz with 10 questions."""
        mock_gemini.return_value = json.dumps(build_ai_quiz())
        url = "https://youtu.be/dQw4w9WgXcQ"
        response = self.client.post(reverse("quiz-list"), {"url": url}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(response.data["questions"]), 10)
        self.assertEqual(response.data["video_url"], VIDEO_URL)
        self.assertIn("created_at", response.data["questions"][0])

    def test_create_quiz_rejects_non_youtube_url(self):
        """Non YouTube URLs return 400."""
        payload = {"url": "https://example.com/video"}
        response = self.client.post(reverse("quiz-list"), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("quiz_app.utils.transcribe_video", side_effect=QuizGenerationError("fail"))
    def test_create_quiz_pipeline_error_returns_500(self, mock_transcribe):
        """A failing pipeline returns 500 and stores nothing."""
        response = self.client.post(reverse("quiz-list"), {"url": VIDEO_URL}, format="json")
        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertFalse(Quiz.objects.exists())

    def test_list_returns_only_own_quizzes(self):
        """The list endpoint only returns quizzes of the logged in user."""
        self.create_quiz(self.user)
        self.create_quiz(self.other)
        response = self.client.get(reverse("quiz-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_patch_updates_title(self):
        """PATCH changes title and description of an own quiz."""
        quiz = self.create_quiz(self.user)
        url = reverse("quiz-detail", args=[quiz.id])
        response = self.client.patch(url, {"title": "New"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["title"], "New")

    def test_foreign_quiz_returns_403(self):
        """Accessing another user's quiz returns 403."""
        quiz = self.create_quiz(self.other)
        response = self.client.get(reverse("quiz-detail", args=[quiz.id]))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_missing_quiz_returns_404(self):
        """A non existing quiz id returns 404."""
        response = self.client.get(reverse("quiz-detail", args=[999]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_own_quiz(self):
        """DELETE removes an own quiz and returns 204."""
        quiz = self.create_quiz(self.user)
        response = self.client.delete(reverse("quiz-detail", args=[quiz.id]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Quiz.objects.filter(id=quiz.id).exists())

    def test_unauthenticated_request_returns_401(self):
        """Requests without auth cookies return 401."""
        self.client.cookies.clear()
        response = self.client.get(reverse("quiz-list"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class UtilsTests(APITestCase):
    """Tests for URL parsing and AI response parsing helpers."""

    def test_extract_video_id_variants(self):
        """Common YouTube URL formats are recognised, others are not."""
        self.assertEqual(extract_video_id(VIDEO_URL), "dQw4w9WgXcQ")
        self.assertEqual(extract_video_id("https://youtu.be/dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertIsNone(extract_video_id("https://vimeo.com/123"))

    def test_parse_quiz_json_strips_code_fences(self):
        """Markdown code fences around the JSON are removed."""
        raw_text = "```json\n" + json.dumps(build_ai_quiz()) + "\n```"
        self.assertEqual(parse_quiz_json(raw_text)["title"], "Quiz")
