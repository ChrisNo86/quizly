# Quizly – Backend

Django REST API for **Quizly**, an app that turns YouTube videos into quizzes.
The backend downloads the audio of a YouTube video with **yt-dlp**, transcribes it
locally with **Whisper AI** and lets **Gemini Flash** generate a quiz with
10 questions and 4 answer options each.

The frontend is provided separately and talks to this backend via REST.

## Tech stack

- Python 3.10+ / Django 5.2 / Django REST Framework
- JWT authentication via **HTTP-only cookies** (`djangorestframework-simplejwt` incl. token blacklist)
- yt-dlp (YouTube audio download)
- openai-whisper (local speech-to-text)
- google-genai (Gemini Flash quiz generation)
- SQLite (development)

## Requirements

- Python 3.10 or newer
- **FFmpeg must be installed globally** and available on your `PATH`.
  Whisper and yt-dlp need it to convert and read the audio files.
  - Windows: `winget install Gyan.FFmpeg` (or `choco install ffmpeg`)
  - macOS: `brew install ffmpeg`
  - Linux (Debian/Ubuntu): `sudo apt install ffmpeg`
  - Check with: `ffmpeg -version`
- Recommended: **Deno** (JavaScript runtime used by yt-dlp for YouTube extraction):
  `winget install --id DenoLand.Deno -e` (Windows) / `brew install deno` (macOS)
- A free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)

## Installation

```bash
git clone https://github.com/ChrisNo86/quizly.git
cd quizly

python -m venv env
# Windows
env\Scripts\activate
# macOS / Linux
source env/bin/activate

pip install -r requirements.txt
```

Create a `.env` file in the project root (next to `manage.py`) based on `.env.example`:

```bash
cp .env.example .env      # Windows: copy .env.example .env
```

Set at least `DJANGO_SECRET_KEY` and `GEMINI_API_KEY`.

| Variable | Default | Description |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | insecure dev key | Django secret key |
| `DJANGO_DEBUG` | `True` | Debug mode |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Allowed hosts |
| `FRONTEND_ORIGINS` | `http://127.0.0.1:5500,http://localhost:5500` | Frontend origins for CORS |
| `AUTH_COOKIE_SECURE` | `False` | Set to `True` when served via HTTPS |
| `AUTH_COOKIE_SAMESITE` | `Lax` | SameSite attribute of the auth cookies |
| `GEMINI_API_KEY` | – | Gemini API key (required for quiz generation) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini Flash model name |
| `WHISPER_MODEL` | `base` | Whisper model (`tiny`, `base`, `small`, `medium`, `large`, `turbo`) |

Then set up the database and start the server:

```bash
python manage.py migrate
python manage.py createsuperuser   # optional, for the admin panel
python manage.py runserver
```

The API runs on `http://127.0.0.1:8000/api/`, the admin panel on `http://127.0.0.1:8000/admin/`.

### Frontend

Serve the frontend e.g. with VS Code Live Server and open it via
**`http://127.0.0.1:5500`** (not `localhost`). Backend and frontend must use the
same host name, otherwise the browser treats the auth cookies as cross-site and
does not send them.

> The first quiz generation downloads the Whisper model (a few hundred MB for `base`).
> Generating a quiz can take a while depending on video length and hardware.

## API endpoints

### Authentication

| Method | Endpoint | Description | Auth |
| --- | --- | --- | --- |
| POST | `/api/register/` | Register a new user (`username`, `email`, `password`, `confirmed_password`) | – |
| POST | `/api/login/` | Log in, sets `access_token` and `refresh_token` HTTP-only cookies | – |
| POST | `/api/logout/` | Blacklists the refresh token and deletes both cookies | ✔ |
| POST | `/api/token/refresh/` | Issues a new `access_token` cookie from the `refresh_token` cookie | refresh cookie |

### Quizzes

| Method | Endpoint | Description | Auth |
| --- | --- | --- | --- |
| POST | `/api/quizzes/` | Creates a quiz from a YouTube URL (`{"url": "..."}`) | ✔ |
| GET | `/api/quizzes/` | Lists all quizzes of the current user | ✔ |
| GET | `/api/quizzes/{id}/` | Returns a single quiz | owner |
| PATCH | `/api/quizzes/{id}/` | Updates `title` and/or `description` | owner |
| DELETE | `/api/quizzes/{id}/` | Deletes a quiz and all its questions | owner |

Status codes follow the official endpoint documentation
(`201`, `200`, `204`, `400`, `401`, `403` for foreign quizzes, `404`, `500`).

## Quiz generation pipeline

1. The URL is validated (YouTube only) and normalized to `https://www.youtube.com/watch?v=<id>`.
2. yt-dlp downloads the audio track and converts it to mp3 with FFmpeg (temporary directory).
3. Whisper transcribes the audio locally.
4. The transcript is sent to Gemini Flash with a prompt that requires valid JSON
   with exactly 10 questions and 4 options each.
5. The response is validated and the quiz is stored together with its questions.

## Project structure

```
core/            Django settings and root URLs
auth_app/        Registration, login, logout, token refresh (cookie JWT)
  api/           serializers, views, urls
  authentication.py  Cookie based JWT authentication class
  utils.py       Cookie and token helper functions
quiz_app/        Quiz and Question models, admin, quiz endpoints
  api/           serializers, views, urls, permissions
  utils.py       yt-dlp / Whisper / Gemini pipeline
```

## Admin panel

Quizzes and their questions can be edited in the Django admin
(questions inline on the quiz page or individually).

## Tests

```bash
python manage.py test
```

The AI pipeline (download, transcription, Gemini) is mocked in the tests.
