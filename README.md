# FinPilot AI

**FinPilot AI** is a personal finance and money management platform designed for salaried employees, students, freelancers, and individuals who want accurate control over income, expenses, budgets, bills, EMIs, cash transactions, savings goals, and investments — **without requiring direct bank account linking**.

## 1. Project Overview

FinPilot AI includes:
- **FastAPI Backend**: REST API, JWT authentication with refresh tokens, bcrypt password hashing, Decimal-safe accounting engine, CSV/PDF bank statement parser, layered categorization, duplicate detection, recurring payment suggestions, budget allocation & daily allowance engine, optional LLM-backed AI assistant with deterministic rule-based fallback, reports & CSV export, and in-app notifications.
- **React + TypeScript Web Dashboard**: Responsive fintech UI covering Landing, Auth (login/register/forgot/reset password), Onboarding, Dashboard, Transactions, Accounts, Income, Budgets, Recurring Payments, Savings Goals, Debt & EMI, Investments, AI Assistant, Reports, Notifications, and Settings (with light/dark mode).
- **Optional Kotlin Android Companion App (`android/`)**: Native Android Studio project implementing explicit consent & OS-permission-gated bank SMS detection, OTP/personal SMS rejection, on-device minimal-field extraction, duplicate-safe WorkManager sync, and device revocation.

## 2. Architecture

```text
[React + Vite + TS Web UI] ──HTTPS/REST──► [FastAPI Backend] ──SQLAlchemy/Alembic──► [PostgreSQL]
[Kotlin Android Companion] ──HTTPS/JWT───►  (/api/mobile/*)                           (or SQLite dev)
                                                │
                                                ├──► Optional OpenAI-compatible LLM API (fallback built-in)
                                                └──► Deterministic Decimal-safe Accounting & Budget Engine
```

## 3. Technology Stack & Justification

| Layer | Technology | Why |
|---|---|---|
| **Web Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Recharts, React Router, TanStack Query | Fast, type-safe, accessible responsive fintech dashboard with real-time cache invalidation. |
| **Backend** | Python 3.13, FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic, PyJWT, bcrypt | Clean OpenAPI documentation, strict input validation, parameterized ORM queries, and Decimal-safe financial math. |
| **Database** | PostgreSQL 16 (production / Docker) + SQLite support (local dev/tests) | Dialect-agnostic SQLAlchemy models (`Uuid`, `Numeric(14,2)`, `JSON`, `DateTime(timezone=True)`) work identically on PostgreSQL and SQLite. |
| **Statement Parsing** | Python `csv` + `dateutil` + `pypdf` | Zero native system-library requirements; fast in-memory parsing of CSV and text-based PDF statements. |
| **AI Assistant** | Optional OpenAI-compatible LLM via `httpx` + deterministic rule-based engine | Exact financial calculations always run in Python/SQL; LLM never performs arithmetic or fabricates numbers. |
| **Android Companion** | Native Kotlin, AndroidX WorkManager, EncryptedSharedPreferences, Retrofit/OkHttp | Standard Android runtime permission model, encrypted token storage, resilient offline sync queue. |

## 4. Project Folder Structure

```text
finpilot-ai/
├── backend/
│   ├── alembic/                  # Alembic config & initial migration
│   ├── app/
│   │   ├── core/                 # Config, DB engine, JWT/bcrypt, Decimal utils, rate limiter
│   │   ├── models/               # SQLAlchemy ORM tables
│   │   ├── schemas/              # Pydantic request/response schemas
│   │   ├── services/             # Accounting, categorization, duplicates, CSV/PDF, budgets, AI, SMS
│   │   └── api/routers/          # All REST API routes
│   ├── tests/                    # Automated pytest suite
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── lib/                  # API client, AuthContext, INR formatter, types
│   │   ├── components/           # Layout, UI primitives, Transaction & Import modals
│   │   └── pages/                # All 15 application screens
│   ├── package.json
│   ├── Dockerfile
│   └── nginx.conf
├── android/                      # Kotlin Android Studio companion project
├── fixtures/                     # Fictional sample CSV statements & SMS JSON fixtures
├── docker-compose.yml
├── .env.example
└── .gitignore
```

## 5. Prerequisites

- **Local Development**: Python 3.11+ (tested on Python 3.13.14), Node.js 20+ (tested on Node v26.13.0)
- **Production / Full Stack**: Docker & Docker Compose (includes PostgreSQL 16)
- **Android Companion Build**: Android Studio Ladybug+ / JDK 17 / Android SDK 35

## 6. Installation Instructions

```bash
# 1. Clone or navigate to repository
cd finpilot-ai

# 2. Copy environment template
cp .env.example .env

# 3. Backend virtualenv & dependencies
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt

# 4. Frontend dependencies
cd ../frontend
npm install
# (On Windows PowerShell with restricted script policy, use: npm.cmd install)
```

## 7. Environment Variable Setup

Copy `.env.example` to `.env` and configure:
- `SECRET_KEY`: Random string (≥ 32 characters) for signing JWTs.
- `DATABASE_URL`: PostgreSQL URL (`postgresql+psycopg://user:pass@localhost:5432/finpilot_db`) or SQLite (`sqlite:///./finpilot.db`) for quick local testing.
- `CORS_ORIGINS`: Comma-separated allowed frontend origins.
- `LLM_API_KEY` *(optional)*: OpenAI-compatible API key. Leave blank to use the built-in rule-based fallback.
- `MARKET_DATA_API_KEY` *(optional)*: Leave blank to use manual investment valuations.
- `SMTP_*` *(optional)*: Email settings for password reset delivery.

## 8. Database Setup

- **With Docker Compose**: PostgreSQL 16 starts automatically with persistent volume `pgdata`.
- **Without Docker**: Install PostgreSQL locally and create `finpilot_db`, OR use `DATABASE_URL=sqlite:///./finpilot.db` for local evaluation.

## 9. Database Migration Instructions

From `backend/`:
```bash
alembic upgrade head
```
To create a new migration after model changes:
```bash
alembic revision --autogenerate -m "describe change"
```

## 10. Frontend Startup Instructions

From `frontend/`:
```bash
npm run dev
# (Windows PowerShell with ExecutionPolicy restrictions: npm.cmd run dev)
```
Opens on `http://localhost:5173` and proxies `/api` to `http://localhost:8000`.

## 11. Backend Startup Instructions

From `backend/` (with virtualenv activated):
```bash
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```
Health check: `http://localhost:8000/api/health`.

## 12. Docker Startup Instructions

```bash
cp .env.example .env
# Edit SECRET_KEY and passwords in .env
docker compose up --build
```
- Web UI: `http://localhost:3000`
- Backend API & Swagger: `http://localhost:8000/docs`
- PostgreSQL: `localhost:5432`

## 13. Android Setup and Build Instructions

1. Open the `android/` directory in **Android Studio** (requires JDK 17 & Android SDK 35).
2. Update `API_BASE_URL` in `android/app/build.gradle.kts` (or inside the app login screen) to point to your HTTPS FinPilot backend.
3. Run unit tests: `./gradlew testDebugUnitTest`.
4. Install on an Android device/emulator: `./gradlew installDebug`.

### Important Android & Google Play Policy Note
- Reading SMS (`RECEIVE_SMS`) is a **restricted permission** on Google Play. Production Play Store distribution requires Play Console Permissions Declaration approval for eligible core use cases; otherwise sideloaded/enterprise/personal builds may be used.
- FinPilot Companion keeps SMS detection **disabled by default**, presents a clear privacy disclosure before asking for permission, strictly ignores OTPs/authentication codes/personal messages, extracts only structured transaction fields, and provides one-tap disable & device revocation.
- **No universal bank coverage is claimed.** Unrecognized SMS formats are flagged as `needs_review` for manual confirmation rather than silently importing wrong amounts.

## 14. API Documentation Location

Interactive OpenAPI / Swagger UI is served automatically by FastAPI:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- Raw OpenAPI JSON: `http://localhost:8000/openapi.json`

## 15. Test Commands

**Backend (pytest):**
```bash
cd backend
.\.venv\Scripts\pytest.exe -v   # macOS/Linux: pytest -v
```

**Frontend (TypeScript check & production build):**
```bash
cd frontend
npm.cmd run typecheck
npm.cmd run build
```

**Android (requires JDK 17 + Android SDK):**
```bash
cd android
./gradlew testDebugUnitTest
```

## 16. Sample Test Data Instructions

All fixtures in `fixtures/` contain **100% fictional data**:
- `fixtures/sample_statement_standard.csv`: Standard Date/Description/Debit/Credit/Reference bank statement including salary, rent, UPI groceries, ATM withdrawal (₹2,000), Swiggy, Netflix, Uber, refund, and fuel.
- `fixtures/sample_statement_custom_columns.csv`: Alternate bank column names (`Txn Date`, `Narration`, `Withdrawal Amt`, `Deposit Amt`) using `DD/MM/YYYY` dates to exercise CSV column mapping.
- `fixtures/sample_statement_duplicates_and_invalid.csv`: Contains duplicate rows, missing description, and invalid date/amount rows to verify preview validation and duplicate flagging.
- `fixtures/sample_sms_messages.json`: Sample bank SMS alerts alongside OTP, personal, promotional, and ambiguous messages.

## 17. Known Limitations

- **Local build environment**: Docker, PostgreSQL, Java/JDK, Gradle, and the Android SDK are not installed in this build environment. Therefore:
  - Backend automated tests ran against SQLite in-memory (while Alembic migrations and SQLAlchemy models are written dialect-agnostically for PostgreSQL 16).
  - The Android companion Kotlin project and unit tests were authored completely, **but could not be compiled or executed on an emulator here**.
- **PDF Statement Extraction**: Text-based PDFs are parsed using `pypdf` regex line matching. Scanned/image-only PDFs cannot be extracted without OCR and return a clear error requesting a CSV export.
- **ML Categorization**: Currently uses deterministic layered rules (user/learned rules corrected from user edits → merchant keyword rules → transaction-type fallback). No separate trained scikit-learn classifier artifact is claimed.
- **Optional External Integrations**: LLM natural-language chat (`LLM_API_KEY`), live market prices (`MARKET_DATA_API_KEY`), and SMTP password-reset emails (`SMTP_*`) require user-supplied credentials. Without them, all core features work with transparent fallbacks.
- **Rate Limiter**: Uses an in-memory sliding-window limiter suitable for single-instance deployments; multi-worker deployments should swap in Redis.

## 18. Security and Privacy Considerations

- Passwords hashed with `bcrypt` (12 rounds); plaintext passwords are never stored or logged.
- Short-lived JWT access tokens + rotating, revocable hashed refresh tokens stored in DB.
- Every endpoint derives data ownership exclusively from the verified JWT subject—never from client-supplied `user_id`.
- Uploaded CSV/PDF statements are parsed in memory and discarded after preview/confirm; raw files are not stored on disk.
- Raw SMS message bodies are parsed on-device and discarded immediately; OTPs, auth codes, and personal conversations are strictly rejected.
- Audit logs record financial entity changes without storing passwords, tokens, OTPs, or raw SMS text.
- Users can export all transactions to CSV or permanently delete their account and associated records from Settings.

## 19. Assumptions Made During Development

- Default currency is **INR (₹)** with Indian numbering formatting (`en-IN` locale via `Intl.NumberFormat`).
- Financial calculations use Python `Decimal` / SQL `NUMERIC(14,2)` and serialize safely to JSON.
- ATM cash withdrawals automatically pair with a user's Cash Wallet (auto-created if none exists) so they never inflate expense totals.
- Expected income sources never create fake completed transactions; users explicitly confirm receipt via "Record Receipt" or import a matching transaction.
- Debt payments without an explicit principal/interest breakdown are recorded honestly as unsplit payments rather than fabricating an amortization split.
- In development/test mode when SMTP is not configured, `/api/auth/forgot-password` returns `dev_reset_token` to allow end-to-end testing of password reset. In production with SMTP configured, the token is never returned in the API response.
