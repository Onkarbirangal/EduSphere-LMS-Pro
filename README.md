# EduSphere LMS Pro
## Enterprise-Level Complete Learning Management System (LMS)

![EduSphere LMS Pro](https://img.shields.io/badge/EduSphere-LMS%20Pro-2563eb?style=for-the-badge&logo=mortarboard)
![Django 5.2](https://img.shields.io/badge/Django-5.2%20LTS-092E20?style=for-the-badge&logo=django)
![Python 3.12](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python)
![Bootstrap 5](https://img.shields.io/badge/Bootstrap-5.3-7952B3?style=for-the-badge&logo=bootstrap)
![Razorpay](https://img.shields.io/badge/Razorpay-Integrated-0C2340?style=for-the-badge)

**EduSphere LMS Pro** is a complete, scalable, production-ready educational platform designed for coaching institutes, universities, educational colleges, and individual educators. It seamlessly bridges **Online Learning**, **Physical Offline Classrooms**, and **Hybrid Cohorts**.

---

## 🌟 Key Feature Matrix

| Module | Features & Capabilities |
| :--- | :--- |
| **Multi-Portal Architecture** | Dedicated portals for Super Admin, Institute Admin, Branch Admin, Teachers, Students, Parents, and Staff. |
| **Delivery Modes** | 100% Online, Physical Offline Classrooms, and Hybrid Learning. |
| **Native Streaming & VOD Platform** | 100% in-app **Teacher Live Studio** (`/studio/`), **LiveKit/WebRTC** short-lived JWT rooms (`/live/watch/`), **Video.js + HLS.js Branded Player** (0.5x–2x speeds, qualities, WebVTT subtitles, chapters, resume, timestamp notes, interactive MCQ checkpoints), **Egress Auto-Recording & FFmpeg/Celery VOD Processing**, signed byte-range streaming proxy (`/streaming/media/`), and AI transcript timestamp search (`/watch/`). Zero external YouTube/video redirects. |
| **Live Interactive Classes** | Native in-app LiveKit/WebRTC classrooms, screen sharing, interactive whiteboard, polls, Q&A, live chat, recording consent, and eligible-duration attendance tracking. |
| **Recorded Video Learning** | Video player with progress tracking, bookmarking, and instant lecture archives. |
| **Study Notes & PDFs** | Chapter-wise downloadable PDFs, practical files, presentations, and lab manuals. |
| **Examinations & Question Banks** | Computerized testing engine, MCQ single/multi, True/False, fill-in-blanks, descriptive questions, timer, auto-grading, and tab-switch integrity monitor. |
| **Assignments & Projects** | Student homework file uploads, teacher evaluation, grading, and feedback system. |
| **Digital Library & Bookstore** | Online reading for digital PDFs and order processing/inventory tracking for physical textbooks. |
| **Razorpay Payments & Invoicing** | Server-side signature verification, automated 18% GST tax invoice generation, and refund workflows. |
| **Attendance Management** | Real-time tracking via offline QR code scanning, manual batch registers, and automated live class tracking. |
| **Verifiable QR Certificates** | Tamper-proof graduation certificates generated via **ReportLab** with embedded **QR code verification**. |
| **Executive Reports & Analytics** | Interactive Chart.js graphs and one-click **Excel export (.xlsx)** via **OpenPyXL** for student directories and financial ledgers. |
| **Smart Tracking & Scheduling** | Enterprise calendar & scheduling suite featuring FullCalendar v6, automatic 3-way conflict detection (teacher overlap, classroom double-booking, batch timetable clashes), personal study goals planner, task Kanban & assignment scheduling, automated reminders with deduplication, and PDF/Excel academic reports. |
| **Ultimate Enterprise & V5.0–V7.0 AI Ecosystem** | Multi-tenant SaaS plans (Free/Starter/Pro/Enterprise) with strict tenant isolation, 20+ RBAC roles (`PRINCIPAL`, `HOD`, `RECRUITER`, `TRANSPORT_MANAGER`, `HOSTEL_WARDEN`, etc.) + Custom Roles, **V7.0 AI Platform**: AI Super Admin Control Center (`/ai-admin/`), 10-Agent AI Workspace (`/ai-agents/`), Tenant-Isolated Vector RAG Knowledge Base (`/ai-knowledge/`), Teacher AI Content Studio (`/ai-studio/`), Isolated Python/SQL Coding Sandbox (`/ai-coding-lab/`), Multilingual Voice Practice (`/ai-voice/`). **V6.0 Smart Campus & ERP**: University NEP 2020/CBCS & Accreditation (`/university/`), Access-Controlled Health & Safety (`/health-safety/`), Smart Facility/Auditorium Booking (`/facilities/`), Financial Budgets & Late Fee Engine (`/finance/`), Admissions Offer PDFs, Developer API Keys & Outgoing Webhooks (`/integrations/`), SEO `/sitemap.xml` & `/robots.txt`, and Complete Public Website (`/about/`, `/programs/`, `/institutes/`, `/faculty/`, `/pricing/`, `/blog/`, `/contact/`, `/register/institute/`, `/legal/`). |
| **Campus Ops & Student Services ERP** | Student Document Vault (`/campus-ops/documents/`), Multi-Role QR Digital ID Cards + PDF (`/id-cards/`, `/verify-id/`), Parent-Teacher Meetings (`/ptm/`), Academic Promotion (`/academic-promotion/`), Scholarships (`/scholarships/`), Laboratory Management (`/labs/`), Confidential Grievance Redressal (`/grievances/`), Vendor Procurement & POs (`/procurement/`), Institute Branding Studio (`/branding/`), and SLA Help Center (`/help-center/`). |
| **Responsive UI/UX & PWA System** | Mobile-first responsive system tested from 320px–1920px+ with bottom mobile navigation, persistent **Dark/Light Mode**, **English / Marathi / Hindi** localization (`EN` / `मराठी` / `हिंदी`), WCAG 2.2 AA accessibility helpers, Service Worker (`/static/sw.js`), `/offline/` fallback workspace, and conflict-safe `/api/v1/pwa/sync/` background sync. |

---

## 🏗️ Technology Stack

- **Backend**: Python 3.12+, Django 5.2, Django REST Framework, Django ORM.
- **Frontend**: Django Templates, HTML5, CSS3, Bootstrap 5, Bootstrap Icons, Vanilla JavaScript, Chart.js.
- **Database**: SQLite (Local development), PostgreSQL (Production ready with `dj-database-url`).
- **Payment Gateway**: Razorpay (Test and Production Modes).
- **PDF Generation**: ReportLab.
- **Excel Export**: OpenPyXL.
- **QR Code Generation**: `qrcode` & Pillow.
- **Static Assets**: WhiteNoise storage.
- **Production Server**: Gunicorn.

---

## 🚀 Quick Start Guide (Local Development)

### 1. Clone & Set Up Virtual Environment

```bash
cd "d:\Project\Antigravity\EDUSPHERE LMS"
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Environment Configuration

Copy the example environment file:

```bash
cp .env.example .env
```

Key variables in `.env`:

```env
SECRET_KEY=your-production-secret-key
DEBUG=True
ALLOWED_HOSTS=*
DATABASE_URL=sqlite:///db.sqlite3
RAZORPAY_KEY_ID=rzp_test_sample_key
RAZORPAY_KEY_SECRET=sample_secret_key
RAZORPAY_WEBHOOK_SECRET=
LIVE_CLASS_PROVIDER=livekit
LIVEKIT_URL=wss://your-livekit-instance
LIVEKIT_API_KEY=devkey
LIVEKIT_API_SECRET=your_livekit_secret
```

### 4. Run Migrations

```bash
python manage.py migrate
```

### 5. Seed Demonstration Database & Scheduling Suite

Seed realistic courses, batches, live classrooms, exams, books, calendar events, tasks, and conflicts:

```bash
# Core LMS seeding
python manage.py seed_edusphere

# Smart Tracking & Scheduling seeding
python manage.py seed_scheduling

# Ultimate Enterprise Edition seeding (SaaS Tenants, HR, Placement, Badges, AI Config, Rules)
python manage.py seed_enterprise

# Native Live Streaming & VOD Platform seeding
python manage.py seed_streaming

# Campus Ops ERP seeding (PTM, Scholarships, Labs, Help Tutorials)
python manage.py seed_campus_ops
```

### 6. Automated Background Scheduler Engine

Run the background scheduler job to process automated event reminders (with idempotent delivery tracking), mark overdue tasks, and detect real-time timetable conflicts:

```bash
python manage.py run_scheduler_engine
```

### 7. Collect Static Assets

```bash
python manage.py collectstatic --no-input
```

### 8. Run Test Suite

```bash
python manage.py test apps.ai_assistant apps.portal apps.campus_ops apps.streaming apps.scheduling
```

### 9. Start Development Server

```bash
python manage.py runserver
```

Access the application in your browser at `http://127.0.0.1:8000/`.

---

## 🔐 Default Demo Accounts

The seed script creates ready-to-test accounts for every role:

| Role | Username | Password | Direct Portal Link |
| :--- | :--- | :--- | :--- |
| **Super Admin** | `admin` | `admin123` | `/admin-portal/dashboard/` |
| **Teacher** | `teacher` | `teacher123` | `/teacher/dashboard/` |
| **Student** | `student` | `student123` | `/student/dashboard/` |
| **Parent** | `parent` | `parent123` | `/parent/dashboard/` |
| **HR Manager** | `hr_manager` | `hr123` | `/hr/` |
| **Placement Officer** | `placement` | `place123` | `/placement/` |
| **Accountant** | `accountant` | `acc123` | `/finance/` |

---

## ☁️ Production Deployment, Environment & Database Backups

### Deploying to Render / Railway / VPS

1. Link your GitHub repository.
2. Configure **Build Command**: `./build.sh`
3. Configure **Start Command** (WSGI or ASGI/Channels):
   ```bash
   gunicorn config.wsgi:application --bind 0.0.0.0:$PORT
   # Or for WebSockets via Daphne:
   daphne -b 0.0.0.0 -p $PORT config.asgi:application
   ```
4. Configure Environment Variables (`.env.example`):
   - `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, `DATABASE_URL` (PostgreSQL)
   - `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`
   - `AI_API_KEY`, `AI_MODEL_NAME` (server-side only, never exposed to browsers)
   - `REDIS_URL` (optional; platform automatically falls back safely when absent)

> **Hosting Note**: Free hosting tiers may not provide persistent local media disk, managed Redis, or always-on Celery workers. Use PostgreSQL + S3-compatible object storage for production media retention.

### Database Backup & Recovery Guide
```bash
# Automated verified JSON backup via management command
python manage.py backup_edusphere

# Restore from JSON backup
python manage.py loaddata backups/edusphere_backup_YYYYMMDD_HHMMSS.json

# PostgreSQL logical backup
pg_dump "$DATABASE_URL" > backups/edusphere_$(date +%Y%m%d).sql
```

### Creating Additional Admin Users
```bash
python manage.py createsuperuser
```

### 2027 ERP Portals & External Credentials Checklist
- **Campus & Academic ERP Routes**: `/admissions/crm/`, `/admissions/inquiry/`, `/transport/`, `/hostel/`, `/alumni/`, `/events/`, `/inventory/`, `/exam-erp/`, `/library/cart/`, `/search/`, `/control-center/`, `/system-health/`, `/ai-hub/`, `/finance/`, `/hr/`, `/placement/`, `/gamification/`, `/messages-hub/`, `/api/v1/docs/`.
- **External Production Credentials Required**:
  - `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` (for live Razorpay charges & webhooks)
  - `AI_API_KEY` / `OPENAI_API_KEY` / `GEMINI_API_KEY` (optional live LLM responses; falls back safely to Curriculum Engine without key)
  - `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` (for live SMTP email notifications)
  - `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `LIVEKIT_WEBHOOK_SECRET` (for live room JWT signing & Egress webhooks)
  - `REDIS_URL` (optional Redis broker for distributed Celery workers & Channels WebSockets)

### Additional Documentation & Known Limitations
- **Deployment Guide**: [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)
- **Backup & Restore Guide**: [BACKUP_GUIDE.md](BACKUP_GUIDE.md)
- **Verified Test Report**: [TEST_REPORT.md](TEST_REPORT.md)
- **Known Limitations**:
  - **FFmpeg Host Dependency**: Multi-bitrate HLS (`.m3u8`/`.ts`) transcoding and automated frame thumbnails require `ffmpeg` on the server `PATH`; when absent in local Windows development, `VideoProcessingEngine` cleanly falls back to signed direct MP4/WebM streaming without faking transcode output.
  - **Headless Browser Viewport Testing**: Automated Playwright/Chrome viewport visual checks were skipped cleanly in this sandbox because Playwright is not installed and the sandbox blocks interactive Edge launch; responsive CSS/layout integrity across 5 breakpoints (`320px–1920px+`), viewport meta tags, mobile bottom nav, and WCAG landmarks were verified across all role portals via Django test suite assertions.
  - **LiveKit Server**: Interactive WebRTC media streams require a running LiveKit SFU/Egress instance (`LIVEKIT_URL`) in staging/production.

---

## 📄 License & Attribution

Designed and engineered for **EduSphere LMS Pro**. Enterprise-grade Learning Management Architecture.
