# EduSphere LMS Pro — Backup & Disaster Recovery Guide

## 1. Database Backups
- **SQLite (Development)**: Copy `db.sqlite3` using SQLite online backup API (`sqlite3 db.sqlite3 ".backup 'backups/edusphere_$(date +%F).sqlite3'"`). Never copy a live `.sqlite3` file while writes are mid-transaction without `.backup`.
- **PostgreSQL (Production)**:
  ```bash
  pg_dump "$DATABASE_URL" --format=custom --file="backups/edusphere_$(date +%F).dump"
  ```
- Encrypt and upload daily database dumps to private off-site object storage with at least 30-day retention and annual archival per `TenantConfiguration.data_retention_days`.

## 2. Media & Private Vault Backups
Back up `MEDIA_ROOT` (including uploaded student academic documents under `campus_ops/student_documents/`, recorded lectures, HLS segments, and institute logos) or enable bucket versioning + cross-region replication in your S3/object storage provider.

## 3. Restore Verification Drill
1. Restore into a staging PostgreSQL database (`pg_restore --clean --if-exists -d edusphere_staging dumpfile.dump`).
2. Run `python manage.py migrate --check` and `python manage.py check`.
3. Verify sample Digital ID QR tokens (`/verify-id/`), certificate verification (`/certificates/verify/`), signed VOD playback, and Razorpay ledger totals against reconciled transaction logs.
