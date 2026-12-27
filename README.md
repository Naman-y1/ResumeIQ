# ResumeIQ

**Make your next career move count.**

ResumeIQ is a full-stack, AI-assisted Smart Resume Analyzer built with Flask, SQLAlchemy, MySQL 8, PyMuPDF, python-docx, and scikit-learn. It helps job seekers compare resumes against target job descriptions, track applications, compare resume revisions side by side, and act on truthful, evidence-based suggestions.

> **Transparency Notice:** ResumeIQ computes a heuristic text, semantic-concept, and skill alignment estimate from detected terms and document structure. It is **not** an official Applicant Tracking System (ATS) score and does **not** predict hiring decisions.

---

## Key Features

- **Modern SaaS Workspace**: Clean light interface with deep navy typography, restrained indigo accents, responsive mobile sidebar, real Chart.js visualizations powered by live backend data, accessible forms, confirmation modals, and clear empty/loading states.
- **Complete Account Lifecycle & Security**: Registration, sign-in, sign-out, Werkzeug `scrypt` password hashing, CSRF protection (`Flask-WTF`), HTTPOnly/SameSite cookies, rate-limited auth endpoints (`Flask-Limiter`), signed expiring **Email Verification & Password Reset** links (`itsdangerous` + SMTP/Mailpit), profile settings, and permanent account deletion.
- **Safe Resume Uploads (PDF & DOCX)**: Enforces a 5 MB upload limit, extension allowlist, binary file signature & DOCX XML verification, ZIP bomb guards, randomized UUID stored filenames, path-traversal protection, and private storage never exposed publicly.
- **Factual Document Parsing, Layout Health & OCR Review**: Extracts text from PDFs (`PyMuPDF`) and DOCX (`python-docx`, including tables and headers) without inventing missing data. Runs **PDF/DOCX Layout & Parser-Friendliness Diagnostics** (multi-column detection, image density, hyperlinks), flags blank/scanned PDFs gracefully, provides an **Interactive OCR / Extracted Text Review** editor, and includes a pluggable `OCRProvider` hook (`app/services/ocr.py`).
- **Custom Skill Taxonomy & Prebuilt Industry Packs**: Detects skills case-insensitively with alias normalization across 8 core categories, plus a UI (`/taxonomy`) to activate one-click industry packs (**Healthcare & Clinical**, **Finance & Accounting**, **Marketing & Growth**, **Mechanical & Civil Engineering**) or define custom skills and aliases.
- **Transparent Scoring with Semantic Concept Matching**: Combines Skill Alignment (50%, weighting Required vs. Preferred), Keyword Coverage (20%), **Semantic & TF-IDF Relevance** (20%, blending `scikit-learn` TF-IDF cosine similarity with conceptual capability clusters such as *"container orchestration"* ↔ `Kubernetes`), and Structure & Evidence (10%).
- **Resume Version Comparison (Before vs. After)**: Compare any two uploaded resume revisions side by side against the same job description (`/analyses/compare`) with exact score deltas, newly matched/dropped skills, quantified bullet delta, and a Chart.js comparison bar chart.
- **Interactive Bullet-Point Coach (STAR / XYZ)**: Audits real experience/project bullets for action verbs and measurable metrics, generating editable, strictly truthful STAR/XYZ templates with one-click copy (never fabricating metrics).
- **Job Application Tracker**: Track every analyzed role across `Saved → Applied → Interview → Offer / Rejected / Archived` stages (`/tracker`) with posting URLs, follow-up dates, overdue reminders, and recruiter notes.
- **Downloadable PDF Reports & History**: Export structured ReportLab PDF reports, browse searchable/paginated history, download original resumes, and delete records with strict per-user ownership enforcement.

---

## Screenshots

| Landing Page | Dashboard Overview |
| --- | --- |
| ![Landing Page Placeholder](docs/screenshots/landing.png) | ![Dashboard Placeholder](docs/screenshots/dashboard.png) |

| Resume Detail, Layout Health & Bullet Coach | Job Match Report & Semantic Bridges |
| --- | --- |
| ![Resume Detail Placeholder](docs/screenshots/resume-detail.png) | ![Analysis Report Placeholder](docs/screenshots/analysis-report.png) |

| Resume Version Comparison (Before vs. After) | Job Application Tracker |
| --- | --- |
| ![Version Compare Placeholder](docs/screenshots/version-compare.png) | ![Job Tracker Placeholder](docs/screenshots/job-tracker.png) |

*(Add screenshots to `docs/screenshots/` after running the application locally.)*

---

## Database Schema (MySQL 8 Normalized ER Diagram)

```mermaid
erDiagram
    users ||--o{ resumes : owns
    users ||--o{ analyses : owns
    users ||--o{ user_custom_skills : defines
    resumes ||--o{ extracted_skills : contains
    resumes ||--o{ analyses : evaluated_in
    analyses ||--o{ analysis_skills : compares

    users {
        int id PK
        varchar full_name
        varchar email UK
        varchar password_hash
        varchar target_role
        boolean email_verified
        datetime created_at
    }

    user_custom_skills {
        int id PK
        int user_id FK
        varchar skill_name
        varchar category
        json aliases_json
        varchar pack_name
    }

    resumes {
        int id PK
        int user_id FK
        varchar original_filename
        varchar stored_filename UK
        varchar file_extension
        int word_count
        varchar parse_status
        longtext extracted_text
        json parsed_metadata_json
    }

    extracted_skills {
        int id PK
        int resume_id FK
        varchar skill_name
        varchar category
        varchar matched_alias
        int frequency
    }

    analyses {
        int id PK
        int user_id FK
        int resume_id FK
        varchar job_title
        varchar company_name
        varchar application_status
        varchar job_url
        date follow_up_date
        double overall_score
        double skill_match_score
        double keyword_coverage_score
        double text_similarity_score
        json score_explanation_json
        json suggestions_json
    }

    analysis_skills {
        int id PK
        int analysis_id FK
        varchar skill_name
        varchar category
        varchar status
        varchar importance
    }
```

---

## Architecture Overview

```text
ResumeIQ/
├── app/
│   ├── __init__.py               # Application factory, error handlers, security headers, CLI commands
│   ├── config.py                 # Env-driven Development / Testing / Production configs
│   ├── extensions.py             # SQLAlchemy, Flask-Migrate, Flask-Login, CSRF, Limiter
│   ├── models/                   # users, user_custom_skills, resumes, extracted_skills, analyses, analysis_skills
│   ├── routes/
│   │   ├── main.py               # Landing page, privacy policy, /health
│   │   ├── auth.py               # Register, login, logout, verify email, password reset, profile, delete account
│   │   ├── dashboard.py          # User dashboard + /api/dashboard/metrics
│   │   ├── resume.py             # Upload, parsed view, layout health, OCR text review, private download, delete
│   │   ├── analysis.py           # New analysis, Before/After version compare, tracking update, PDF export, history
│   │   ├── tracker.py            # Job Application Tracker pipeline view
│   │   └── taxonomy.py           # Custom Skill Taxonomy Manager & prebuilt industry packs
│   ├── services/
│   │   ├── ocr.py                # Optional OCRProvider protocol (Null + Tesseract hook)
│   │   ├── parser.py             # PDF/DOCX extraction, layout diagnostics & factual metadata parsing
│   │   ├── skill_taxonomy.py     # Core taxonomy + 4 prebuilt industry packs + custom JSON loader
│   │   ├── skill_extractor.py    # Alias-aware, boundary-safe skill extraction
│   │   ├── semantic_matcher.py   # Local conceptual capability clusters + scikit-learn TF-IDF cosine
│   │   ├── bullet_coach.py       # Truthful STAR / XYZ bullet-point audit & rewrite templates
│   │   ├── analyzer.py           # Transparent weighted scoring & ethical improvement coaching
│   │   ├── report_generator.py   # ReportLab downloadable PDF report builder
│   │   ├── email_service.py      # Signed expiring tokens (itsdangerous) + SMTP delivery
│   │   └── workspace_service.py  # Transactional orchestration keeping routes thin
│   └── utils/                    # Strict file validation, input validators, security helpers
├── templates/                    # Responsive Jinja2 UI pages
├── static/                       # Custom SaaS CSS, Chart.js & interactive JS, SVG mark
├── migrations/                   # Alembic versions (0001, 0002) + standalone MySQL 8 DDL
├── tests/                        # Automated pytest suite using synthetic resumes only
├── uploads/                      # Private local upload storage (git-ignored)
├── Dockerfile                    # Non-root production container with Gunicorn + healthcheck
├── docker-compose.yml            # Full stack: Flask + MySQL 8 + Redis (+ optional Mailpit)
├── render.yaml                   # Render cloud deployment blueprint
├── .github/workflows/ci.yml      # Automated GitHub Actions pytest + coverage workflow
├── .env.example
├── requirements.txt
└── run.py
```

---

## Technology Stack

- **Backend**: Python 3.11+, Flask 3.1, Flask-SQLAlchemy, Flask-Migrate (Alembic), Flask-Login, Flask-WTF, Flask-Limiter, Gunicorn
- **Database & Cache**: MySQL 8.0 (`PyMySQL` + `cryptography`), Redis 7 (optional rate-limit backend in Docker/production)
- **Document & NLP Processing**: `PyMuPDF`, `python-docx`, `scikit-learn`, `ReportLab`
- **Frontend**: HTML5, CSS3, Bootstrap 5, Vanilla JavaScript, Chart.js 4, Lucide Icons
- **Testing & CI**: `pytest`, `pytest-cov`, GitHub Actions

---

## Setup Instructions (Windows & VS Code)

### Option 1: Docker Compose (Fastest Full Stack: Flask + MySQL 8 + Redis)

1. Copy `.env.example` to `.env` and set strong values for `SECRET_KEY` and `MYSQL_PASSWORD`.
2. Build and launch the entire stack (migrations run automatically on container startup):

```powershell
docker compose up --build
```

- App: **http://127.0.0.1:5000**
- Optional local email inbox viewer (Mailpit) to test email verification & password resets:
  ```powershell
  docker compose --profile mail up --build
  ```
  Set `MAIL_SERVER=mailpit` in `.env` and open **http://127.0.0.1:8025**.

### Option 2: Native Local Setup in VS Code (Windows)

1. Open the `ResumeIQ` folder in VS Code and open the integrated PowerShell terminal (**Ctrl + `` ` ``**).
2. Create and activate the virtual environment, then install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
   Select `.\.venv\Scripts\python.exe` via **Ctrl + Shift + P → Python: Select Interpreter**.
3. Copy `.env.example` to `.env` and generate a strong `SECRET_KEY`:
   ```powershell
   Copy-Item .env.example .env
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
4. **Configure MySQL 8** (create DB & user in MySQL Workbench or CLI):
   ```sql
   CREATE DATABASE IF NOT EXISTS resumeiq CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER IF NOT EXISTS 'resumeiq_user'@'localhost' IDENTIFIED BY 'your_strong_password';
   GRANT ALL PRIVILEGES ON resumeiq.* TO 'resumeiq_user'@'localhost';
   FLUSH PRIVILEGES;
   ```
   Update `MYSQL_USER`, `MYSQL_PASSWORD`, and `MYSQL_DATABASE` in `.env` *(or for temporary offline testing without MySQL, set `DATABASE_URL=sqlite:///resumeiq_local.db`)*.
5. Apply migrations and run the app:
   ```powershell
   flask db upgrade
   python run.py
   ```
   Open **http://127.0.0.1:5000**.
6. *(Optional development demo data)*:
   ```powershell
   flask seed-demo
   ```
   Creates synthetic demo user `demo@resumeiq.app` / `DemoPass123!`.

---

## Routes & JSON Endpoints

| Endpoint | Methods | Auth | Description |
| --- | --- | --- | --- |
| `/`, `/privacy`, `/health` | `GET` | Public | Landing page, privacy policy, health check |
| `/register`, `/login`, `/logout` | `GET/POST` | Public/Auth | Account registration, sign-in, CSRF sign-out |
| `/forgot-password`, `/reset-password/<token>` | `GET/POST` | Public | Signed expiring password reset flow |
| `/verify-email/<token>`, `/profile/resend-verification` | `GET/POST` | Public/Owner | Signed email verification flow |
| `/profile`, `/profile/delete` | `GET/POST` | Owner | Account settings, password change, permanent deletion |
| `/dashboard`, `/api/dashboard/metrics` | `GET` | Owner | Workspace dashboard and live JSON metrics |
| `/resumes`, `/resumes/<id>` | `GET/POST` | Owner | Upload PDF/DOCX, parsed breakdown, layout health, bullet coach |
| `/resumes/<id>/review-text`, `/resumes/<id>/retry-ocr` | `POST` | Owner | Interactive OCR/text editor & re-extraction |
| `/resumes/<id>/download`, `/resumes/<id>/delete` | `GET/POST` | Owner | Private file download & cascading deletion |
| `/analyses/new`, `/analyses/<id>` | `GET/POST` | Owner | Run match analysis & inspect full report + semantic overlap |
| `/analyses/compare` | `GET/POST` | Owner | Before vs. After resume version comparison |
| `/analyses/<id>/tracking` | `POST` | Owner | Update application pipeline stage, URL, follow-up date & notes |
| `/analyses/<id>/report.pdf`, `/analyses/<id>/json` | `GET` | Owner | Downloadable PDF report & JSON data |
| `/analyses`, `/analyses/<id>/delete` | `GET/POST` | Owner | Paginated history & deletion |
| `/tracker` | `GET` | Owner | Job Application Tracker pipeline board |
| `/taxonomy`, `/taxonomy/skills`, `/taxonomy/packs/<key>/activate` | `GET/POST` | Owner | Custom skill taxonomy & industry pack management |

---

## Running Automated Tests

All tests use an isolated in-memory database and synthetic PDF/DOCX documents only:

```powershell
pytest -v --cov=app --cov-report=term-missing
```

---

## Cloud Deployment Notes (Render / Railway / Fly.io)

1. Push this repository to GitHub (never commit `.env` or `uploads/`).
2. Provision a managed **MySQL 8** database and optional **Redis** instance.
3. Deploy using the included `Dockerfile` (or `render.yaml` on Render) with environment variables:
   - `FLASK_ENV=production`
   - `SECRET_KEY=<strong-random-64-char-hex>`
   - `DATABASE_URL=mysql+pymysql://user:pass@host:3306/resumeiq?charset=utf8mb4`
   - `SESSION_COOKIE_SECURE=true` and `REMEMBER_COOKIE_SECURE=true`
   - `RATELIMIT_STORAGE_URI=redis://...`
   - Optional `MAIL_SERVER` / `MAIL_USERNAME` / `MAIL_PASSWORD` for transactional email delivery.

---

## License

MIT License — see [LICENSE](LICENSE).
