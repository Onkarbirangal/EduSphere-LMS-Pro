# EduSphere LMS Pro — Production Deployment Guide

## 1. Runtime Architecture
- **Web & WebSockets (ASGI)**: `daphne -b 0.0.0.0 -p 8000 config.asgi:application` (or `gunicorn config.wsgi:application` behind Nginx + Daphne for `/ws/`).
- **Task Queue**: Celery worker (`celery -A config worker -l info`) backed by Redis (`REDIS_URL`).
- **Media Processing**: Install `ffmpeg` on the server host for automatic multi-bitrate HLS (`.m3u8`/`.ts`) packaging and thumbnail extraction. Without FFmpeg, EduSphere cleanly falls back to direct MP4/WebM signed byte-range delivery.
- **Live Classrooms**: Self-hosted or cloud LiveKit SFU + Egress server configured via `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, and `LIVEKIT_WEBHOOK_SECRET`.

## 2. Environment Setup
Copy `.env.example` to `.env` and populate production secrets:
1. Set `DEBUG=False`, a high-entropy `SECRET_KEY`, and `ALLOWED_HOSTS=yourdomain.com`.
2. Point `DATABASE_URL` to PostgreSQL (`postgres://user:pass@host:5432/edusphere`).
3. Configure Razorpay live keys (`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`).
4. Configure SMTP (`EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST`, `EMAIL_PORT`, credentials).
5. Configure Redis (`REDIS_URL`) and private media signing (`MEDIA_SIGNING_SECRET`, object storage bucket/credentials).
6. Configure AI provider keys server-side (`AI_API_KEY` / `OPENAI_API_KEY` / `GEMINI_API_KEY`).

## 3. Build & Release Steps
```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --no-input
python manage.py check --deploy
```
Or run `./build.sh` on Render/PaaS deployments.

## 4. Security & SSL Checklist
- Serve exclusively over HTTPS so PWA Service Worker (`/static/sw.js`), WebRTC camera/mic (`navigator.mediaDevices`), and `SESSION_COOKIE_SECURE` / `CSRF_COOKIE_SECURE` enforce strict transport security.
- Never expose `MEDIA_ROOT` publicly behind Nginx if using remote private object storage; all student video/document downloads route through authenticated permission checks and short-lived HMAC/JWT signed endpoints (`/streaming/media/<token>/`, `/campus-ops/documents/<id>/download/`).
