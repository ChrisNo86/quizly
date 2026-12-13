"""Quiz generation pipeline: YouTube download, Whisper transcription, Gemini quiz."""

import json
import os
import re
import tempfile
from functools import lru_cache

import whisper
import yt_dlp
from django.conf import settings
from django.db import transaction
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from quiz_app.models import Question, Quiz

QUESTION_COUNT = 10
OPTION_COUNT = 4
AUDIO_BASENAME = "audio"
AUDIO_CODEC = "mp3"
YOUTUBE_ID_PATTERN = re.compile(
    r"^(?:https?://)?(?:www\.|m\.)?"
    r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/|live/)|youtu\.be/)"
    r"([A-Za-z0-9_-]{11})"
)
CODE_FENCE_PATTERN = re.compile(r"^```(?:json)?\s*|\s*```$")

QUIZ_PROMPT = """Based on the following transcript, generate a quiz in valid JSON format.

The quiz must follow this exact structure:
{
  "title": "Create a concise quiz title based on the topic of the transcript.",
  "description": "Summarize the transcript in no more than 150 characters.",
  "questions": [
    {
      "question_title": "The question goes here.",
      "question_options": ["Option A", "Option B", "Option C", "Option D"],
      "answer": "The correct answer from the above options"
    }
  ]
}

Requirements:
- Exactly 10 questions.
- Each question must have exactly 4 distinct answer options.
- Only one correct answer per question; it must be one of the "question_options".
- Write the quiz in the language of the transcript.
- The output must be valid JSON and parsable using Python's json.loads().
- Do not include explanations, comments, or any text outside the JSON.

Transcript:
"""


class QuizGenerationError(Exception):
    """Raised when a quiz cannot be generated from a video."""


def extract_video_id(url):
    """Return the 11 character YouTube video id or None for non YouTube URLs."""
    match = YOUTUBE_ID_PATTERN.match(url.strip())
    return match.group(1) if match else None


def build_video_url(video_id):
    """Return the canonical YouTube watch URL for a video id."""
    return f"https://www.youtube.com/watch?v={video_id}"


def build_download_options(target_dir):
    """Return yt-dlp options that store the audio track as mp3 in target_dir."""
    return {
        "format": "bestaudio/best",
        "outtmpl": os.path.join(target_dir, f"{AUDIO_BASENAME}.%(ext)s"),
        "quiet": True,
        "noplaylist": True,
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": AUDIO_CODEC}],
    }


def download_audio(video_url, target_dir):
    """Download the audio track of a YouTube video and return the file path."""
    try:
        with yt_dlp.YoutubeDL(build_download_options(target_dir)) as downloader:
            downloader.download([video_url])
    except yt_dlp.utils.DownloadError as error:
        raise QuizGenerationError("Could not download the YouTube video.") from error
    return os.path.join(target_dir, f"{AUDIO_BASENAME}.{AUDIO_CODEC}")


@lru_cache(maxsize=1)
def load_whisper_model():
    """Load the configured Whisper model once and keep it in memory."""
    return whisper.load_model(settings.WHISPER_MODEL)


def transcribe_audio(audio_path):
    """Transcribe an audio file with Whisper and return the plain text."""
    result = load_whisper_model().transcribe(audio_path, fp16=False)
    return result["text"].strip()


def transcribe_video(video_url):
    """Download a YouTube video's audio into a temp dir and transcribe it."""
    with tempfile.TemporaryDirectory() as temp_dir:
        audio_path = download_audio(video_url, temp_dir)
        transcript = transcribe_audio(audio_path)
    if not transcript:
        raise QuizGenerationError("The video transcript is empty.")
    return transcript


def request_quiz_from_gemini(prompt):
    """Send the prompt to Gemini Flash and return the raw response text."""
    if not settings.GEMINI_API_KEY:
        raise QuizGenerationError("GEMINI_API_KEY is not configured.")
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    config = genai_types.GenerateContentConfig(response_mime_type="application/json")
    try:
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL, contents=prompt, config=config
        )
    except genai_errors.APIError as error:
        raise QuizGenerationError("The AI service could not generate a quiz.") from error
    return response.text or ""


def parse_quiz_json(raw_text):
    """Parse the AI response into a dict, tolerating markdown code fences."""
    cleaned_text = CODE_FENCE_PATTERN.sub("", raw_text.strip())
    try:
        return json.loads(cleaned_text)
    except json.JSONDecodeError as error:
        raise QuizGenerationError("The AI response is not valid JSON.") from error


def validate_question(question):
    """Ensure a question has a title, 4 options and an answer among them."""
    options = question.get("question_options") if isinstance(question, dict) else None
    if not isinstance(options, list) or len(options) != OPTION_COUNT:
        raise QuizGenerationError("Each question needs exactly 4 options.")
    if not question.get("question_title") or question.get("answer") not in options:
        raise QuizGenerationError("Each question needs a title and a valid answer.")


def validate_quiz_data(quiz_data):
    """Ensure the generated quiz has a title and exactly 10 valid questions."""
    questions = quiz_data.get("questions") if isinstance(quiz_data, dict) else None
    if not isinstance(questions, list) or len(questions) != QUESTION_COUNT:
        raise QuizGenerationError("The quiz must contain exactly 10 questions.")
    if not quiz_data.get("title"):
        raise QuizGenerationError("The quiz needs a title.")
    for question in questions:
        validate_question(question)


def generate_quiz_data(transcript):
    """Create validated quiz data from a transcript using Gemini Flash."""
    raw_text = request_quiz_from_gemini(QUIZ_PROMPT + transcript)
    quiz_data = parse_quiz_json(raw_text)
    validate_quiz_data(quiz_data)
    return quiz_data


def build_question(quiz, question_data):
    """Build an unsaved Question instance from generated question data."""
    return Question(
        quiz=quiz,
        question_title=question_data["question_title"],
        question_options=question_data["question_options"],
        answer=question_data["answer"],
    )


@transaction.atomic
def save_quiz(owner, video_url, quiz_data):
    """Persist a quiz and all of its questions in one transaction."""
    quiz = Quiz.objects.create(
        owner=owner,
        title=str(quiz_data["title"])[:255],
        description=str(quiz_data.get("description", "")),
        video_url=video_url,
    )
    Question.objects.bulk_create([build_question(quiz, q) for q in quiz_data["questions"]])
    return quiz


def create_quiz_from_url(owner, video_url):
    """Run the full pipeline (download, transcribe, generate, save) for a URL."""
    transcript = transcribe_video(video_url)
    quiz_data = generate_quiz_data(transcript)
    return save_quiz(owner, video_url, quiz_data)
