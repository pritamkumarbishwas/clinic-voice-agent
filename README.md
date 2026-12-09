# Clinic Voice Agent

Real-time Hindi/Hinglish phone receptionist for a small clinic. A caller talks
to a LiveKit agent, the agent answers verified clinic questions, checks doctor
availability, books appointments, and looks up, cancels, or reschedules an
appointment after verifying the booking reference and registered phone. Every
call is stored for analysis and latency benchmarking.

The project has two surfaces:

- **Public patient call page** at `/` - no login, starts a voice session.
- **Protected admin dashboard** under `/admin/*` - JWT cookie login, call log,
  appointments, clinic profile editor, and latency dashboards.

## Features

### Real-time voice receptionist

- Hindi/Hinglish voice conversations in the browser, powered by LiveKit.
- Sarvam speech-to-text, language model, and text-to-speech integration.
- Natural barge-in and an explicit voice-interrupt control.
- Clinic-aware answers based on the current clinic profile and active doctors.
- Safe fallback responses for provider timeouts and failures; the assistant
  does not claim an appointment succeeded unless the booking is confirmed.

### Appointment and clinic operations

- Check doctor availability and book appointments from a voice call or the
  public booking API.
- Look up, cancel, or reschedule a future confirmed appointment after verifying
  its booking reference and registered phone number.
- Manage doctors, working hours, and appointment slots in the admin dashboard.
- Edit clinic details and manage optional clinic FAQ and document knowledge.
- Upload supported knowledge documents for optional retrieval-augmented
  generation (RAG).

### Call insights and reliability

- Persist call records and paginated transcripts in MongoDB.
- Generate post-call summaries, sentiment, intent, follow-up, and compliance
  flags, with a deterministic fallback analyzer.
- Track speech and provider errors alongside per-stage voice latency.
- Run labeled benchmark sessions and review latency reports, including
  p50/p95/p99 statistics.
- Protect admin routes with JWT-backed, HTTP-only authentication cookies.

### Technology

| Area | Technologies |
| --- | --- |
| Frontend | React, Vite, Redux Toolkit, LiveKit Client |
| Backend | Python, FastAPI, LiveKit Agents |
| Voice AI | Sarvam STT, LLM, and TTS |
| Data and retrieval | MongoDB Atlas, optional OpenAI embeddings |
| Quality and delivery | Pytest, Ruff, frontend tests, Docker, GitHub Actions |

## Architecture

```
Browser (React + LiveKit)          LiveKit Cloud               Sarvam
        |                               |                        |
        |-- join room + run_id -------->|                        |
        |                               |-- agent dispatch       |
        |                               |    (run_id metadata)   |
        |                        Python agent ------------------>| STT / LLM / TTS
        |                               |                        |
        |<---------- audio -------------|                        |
                                      |
                                   FastAPI
                                      |
                                   MongoDB Atlas
                             users / clinic / calls / call_turns /
                             slots / appointments / benchmark_runs
```

During a call, the agent keeps the LiveKit chat context across turns. If the
LLM errors or exceeds `LLM_TIMEOUT_SECONDS`, it logs the failure and speaks a
short Hinglish fallback instead of leaving the caller in silence. TTS streams
over Sarvam's WebSocket API and falls back to Sarvam's HTTP API if streaming
fails. TTS errors are logged and counted; repeated failures do not immediately
end the call.

### Receptionist prompt

The receptionist rules live in `backend/app/prompts/receptionist.py`. The
prompt is built at call time from the MongoDB clinic profile and active doctor
roster, so edits in `/admin/clinic` apply to the next call. It is Hindi/Hinglish
only, answers verified clinic questions, checks availability, and books
appointments. It can also look up, cancel, or reschedule a future confirmed
appointment when the caller provides both the booking reference and registered
phone. Insurance, billing, reports, records, complaints, and human-support
requests are referred to the configured clinic phone; the assistant does not
promise callbacks or transfers. It asks callers to
repeat unclear speech, says staff will confirm missing clinic information,
refuses diagnosis or medicine requests, and never treats a failed or unverified
tool result as a successful booking. The prompt version is stored in
`calls.agent_config.prompt.version` for benchmark comparison.

Flow after a call ends:

1. `backend/app/agent/worker.py` writes the finished call and finalizes the
   transcript. `backend/agent.py` is a compatibility entry point for the
   LiveKit CLI.
2. The analysis worker claims the call and asks Sarvam LLM for a short summary,
   sentiment, intent, follow-up, and compliance flags.
3. If the LLM call fails or is invalid, a deterministic rule-based analyzer is
   used. Analysis status is stored as `pending`, `running`, `completed`, or
   `failed` (with retry count and error).
4. Latency metrics from LiveKit are stored on `call_turns` and aggregated by
   `/api/analytics/latency`.

## Prerequisites

- Python 3.12-3.14 (CI and Docker use 3.12)
- Node.js 22+ (CI uses 22)
- LiveKit Cloud project
- Sarvam API key
- MongoDB Atlas replica set (transactions are required for booking)

## Setup

Backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
# create backend/.env from .env.example and fill in
# LIVEKIT_*, SARVAM_API_KEY, MONGODB_URI, and JWT_SECRET
.\.venv\Scripts\python.exe scripts\seed_data.py
.\.venv\Scripts\python.exe scripts\seed_clinic.py
.\.venv\Scripts\python.exe scripts\create_admin.py --email admin@example.com
```

Frontend:

```powershell
cd frontend
npm install
# create frontend/.env from .env.example
```

`frontend/.env` can leave `VITE_API_URL` empty to use the Vite `/api` proxy.
If set, it must point at the API, e.g. `http://localhost:8000`.

## Run

Open four terminals from the repo root (or run the analysis worker inside the
API process with `ANALYSIS_WORKER_ENABLED=true`).

```powershell
# 1. API (embedded analysis worker is disabled by default)
cd backend
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

```powershell
# 2. LiveKit agent
cd backend
.\.venv\Scripts\python.exe agent.py dev
```

```powershell
# 3. Post-call analysis worker (run separately, or set
# ANALYSIS_WORKER_ENABLED=true to embed it in the API process)
cd backend
.\.venv\Scripts\python.exe -m app.workers.analysis_worker
```

```powershell
# 4. Frontend
cd frontend
npm run dev
```

Open `http://localhost:5173` for the public patient page.
Open `http://localhost:5173/admin/login` and use the admin account created
above.

The browser plays the agent's remote audio track and shows an `Enable audio`
prompt if autoplay is blocked. The agent supports automatic barge-in: start
speaking while it talks and LiveKit interrupts the current speech. While the
receptionist is speaking, a `Stop AI voice` button sends an explicit interrupt
to the agent. `End call` disconnects the room and cleans up microphone tracks,
audio elements, timers, and pending token requests. If the agent or room
disconnects, the same cleanup runs automatically. Clinic details are loaded from
the `clinic` collection on each call, so changes in `/admin/clinic` apply to the
next conversation.

## Environment variables

See `backend/.env.example` for the full list. The important groups are:

- LiveKit: `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`,
  `LIVEKIT_AGENT_NAME`
- Sarvam: `SARVAM_API_KEY`
- MongoDB: `MONGODB_URI`, `MONGODB_DATABASE`
- Auth: `JWT_SECRET` (32+ chars), `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES`,
  `VOICE_SESSION_TTL_MINUTES`, `AUTH_COOKIE_NAME`, `COOKIE_SECURE`,
  `COOKIE_SAMESITE`
- Runtime: `APP_ENV`, `TRUSTED_HOSTS`, `DATABASE_TIMEOUT_MS`
- Clinic: `CLINIC_TIMEZONE` (default `Asia/Kolkata`), `CORS_ORIGINS`
- STT: `STT_LANGUAGE`, `STT_STREAM_TYPE`, `STT_MODE`, `STT_ENDPOINTING`,
  `STT_TRANSCRIPTION_TIMEOUT` (`STT_ENDPOINTING` must stay `vad`; the agent
  uses Sarvam's server VAD and sends the active doctor roster as a terminology
  hint. Keyterm lists are not exposed by the current Sarvam plugin.)
- LLM: `LLM_MODEL` (default `sarvam-105b`), `LLM_TIMEOUT_SECONDS`
  (default `12.0`; on timeout the agent speaks a short Hinglish fallback),
  `LLM_MAX_TOKENS` (default `200`; caps long spoken replies)
- TTS: `TTS_LANGUAGE`, `TTS_MODEL`, `TTS_SPEAKER`, `TTS_PACE`,
  `TTS_SAMPLE_RATE` (default `24000`), `TTS_TIMEOUT_SECONDS` (default `8.0`),
  `TTS_MIN_BUFFER_SIZE`, `TTS_MAX_CHUNK_LENGTH`
- Session: `SESSION_MAX_UNRECOVERABLE_ERRORS` (default `10`; keeps the call
  alive through repeated provider failures before LiveKit closes it)
- VAD: `VAD_MIN_SPEECH_DURATION`, `VAD_MIN_SILENCE_DURATION`,
  `VAD_PREFIX_PADDING_DURATION`, `VAD_ACTIVATION_THRESHOLD`,
  `VAD_DEACTIVATION_THRESHOLD`
- Turn taking: `MIN_ENDPOINTING_DELAY`, `MAX_ENDPOINTING_DELAY`,
  `INTERRUPTION_MIN_DURATION`, `PREEMPTIVE_TTS`
- Analysis: `ANALYSIS_MODEL`, `ANALYSIS_MAX_ATTEMPTS`,
  `ANALYSIS_POLL_SECONDS`, `ANALYSIS_TIMEOUT_SECONDS`,
  `ANALYSIS_WORKER_ENABLED` (default `false`), `ANALYSIS_TRANSCRIPT_CHARS`
- RAG: `OPENAI_API_KEY`, `RAG_ENABLED`, `OPENAI_EMBEDDING_MODEL`,
  `RAG_TOP_K`, `RAG_MIN_SCORE`, `RAG_CHUNK_CHARS`, `RAG_CHUNK_OVERLAP`,
  `RAG_TIMEOUT_SECONDS`, `RAG_MAX_UPLOAD_BYTES`, `RAG_MAX_PDF_PAGES`,
  `RAG_MAX_DOCUMENTS`
- Operations: `LOG_LEVEL`, `SENTRY_DSN`, `SENTRY_ENVIRONMENT`,
  `RATE_LIMIT_ENABLED`, `TRUST_PROXY_HEADERS` (default `false`; only enable
  behind a trusted proxy that sets `X-Forwarded-For`)

`Settings.validate()` checks required values and fails fast with a readable
list of invalid names at API and agent startup.

Do not commit `.env` files. The root `.gitignore` ignores them and keeps
`.env.example`.

## Data model

- `users`: admin accounts with Argon2 password hashes and roles
- `clinic`: single clinic profile used by the agent prompt
- `calls`: one document per call with `run_id`, transcript, summary, analysis
  fields, booking outcome, `appointment_reference`, `tool_calls`,
  `barge_in_count`, `speech_count`, `stt_error_count`, `stt_timeout_count`,
  `empty_transcript_count`,
  `llm_error_count`, `tts_error_count`
- `call_turns`: one document per transcript turn with stage latencies
  (`endpoint_latency_ms`, `stt_latency_ms`, `llm_latency_ms`,
  `tts_latency_ms`, `end_to_audio_ms`, `playback_latency_ms`)
- `benchmark_runs`: one document per benchmark run with call counts and status
- `clinic_knowledge`: clinic FAQ and uploaded knowledge documents for optional
  retrieval-augmented generation
- `slots` / `appointments` / `doctors`: clinic booking state. Appointments store
  a patient-facing `CLN-XXXXXX` reference; the internal `_id` stays private.
  REST-created appointments also store `api_idempotency_key`,
  `api_idempotency_fingerprint`, `source`, and an optional
  `voice_session_room`.

## API

All routes are available under `/api/v1`. The legacy `/api` paths remain as
compatibility aliases. Responses use `detail` plus a structured `error` object
with `code`, `message`, `details`, and `request_id`.

Public:

- `GET /health`, `GET /api/v1/health`, `GET /api/v1/health/live`
- `GET /api/v1/ready`
- `POST /api/v1/voice/session` - LiveKit token plus a short-lived
  `session_token`. With `run_id`, an admin session is required and the run id
  is copied into every call/turn.
- `GET /api/v1/generate-token` - legacy LiveKit token endpoint.
- `GET /api/v1/doctors` - active doctors. `include_inactive=true` requires
  admin.
- `GET /api/v1/appointments/availability?date=2026-11-02&doctor=Dr.%20Sharma`
- `POST /api/v1/appointments` - public booking. Send an `Idempotency-Key`
  header to make retries safe. An optional `X-Voice-Session` token is
  validated when supplied.
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`

Admin (JWT cookie):

- `GET /api/v1/auth/me`
- `GET /api/v1/appointments?status=confirmed&doctor=Dr.%20Sharma&date=2026-11-02`
- `PATCH /api/v1/appointments/{appointment_id}` - reschedule with
  `{"slot_id": "..."}`.
- `POST /api/v1/appointments/{appointment_id}/cancel`
- `GET /api/v1/calls?page=1&page_size=20&run_id=baseline-1`
- `GET /api/v1/calls/{call_id}`
- `GET /api/v1/calls/{call_id}/transcript?page=1&page_size=200`
- `POST /api/v1/calls/{call_id}/analyze` - requeue a failed or pending analysis
- `GET /api/v1/doctors`
- `GET /api/v1/clinic`
- `PUT /api/v1/clinic`
- `GET /api/v1/analytics?from=2026-10-01&to=2026-10-29`
- `GET /api/v1/analytics/runs`
- `GET /api/v1/analytics/latency?run_id=baseline-1`

## Frontend routes

- `/` - public patient call page
- `/admin/login` - admin sign in
- `/admin/live` - admin call page with benchmark run label
- `/admin/appointments` - patient bookings
- `/admin/calls` - call log and transcripts
- `/admin/doctors` - doctor profiles, schedules, and slot generation
- `/admin/clinic` - clinic profile editor
- `/admin/knowledge` - clinic FAQ and document knowledge management
- `/admin/latency` - benchmark latency dashboard

## Benchmark and scenario suite

Use a fixed test run so results are comparable. The manual script contains the
20-call latency benchmark plus Phase 2, Phase 4, and STT checks, covering more
than 30 FAQ and conversation scenarios.

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\benchmark.py start --label baseline
```

Copy the printed `run_id` into the **Test run label** field on the admin Live
call page, then complete the scenarios in `benchmark-script.md`. The script
includes a per-call table for transcription accuracy, response relevance,
audible playback, barge-in, the **Stop AI voice** control, first-audio latency,
and disconnect cleanup.

Check progress:

```powershell
.\.venv\Scripts\python.exe scripts\benchmark.py status --run-id <run_id>
```

Generate the report:

```powershell
.\.venv\Scripts\python.exe scripts\report_latency.py --run-id <run_id> --format both --output reports\<run_id>
```

Mark the run finished:

```powershell
.\.venv\Scripts\python.exe scripts\benchmark.py finish --run-id <run_id> --notes "baseline"
```

The report contains p50/p95/p99, min, max, sample counts per stage, booking
success rate, barge-in count, and the slowest calls. It also reports STT
provider errors, no-transcript timeouts, empty final transcripts, and the share
of calls affected by an STT failure. A fresh database has no benchmark numbers;
they must be collected with real calls.

Word error rate is not calculated automatically because calls are not recorded.
Accuracy is reviewed in the benchmark script using the named-phrase cases, while
runtime failures and transcription latency are measured automatically.

## Deployment

`backend/Dockerfile` builds the API/agent image, and `.github/workflows/ci.yml`
runs backend tests, a Docker build, plus frontend lint/test/build. See
[`docs/deployment.md`](docs/deployment.md) for provider-neutral steps covering
the API, agent worker, static frontend, MongoDB Atlas, LiveKit Cloud, and Sarvam.

## Tests and checks

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check app agent.py main.py tests scripts
```

```powershell
cd frontend
npm run lint
npm test
npm run build
```

## Known limitations

- Single clinic, not multi-tenant.
- No telephony or external CRM integration; MongoDB calls are the CRM.
- The benchmark script is manual; results depend on network and caller speech.
- LLM summaries can fail; the rule-based fallback keeps the pipeline usable.
- TTS fallback uses the same Sarvam provider over HTTP; a full Sarvam outage
  still affects both transports.
- LiveKit credentials and a real phone/audio environment are required for
  end-to-end voice validation.
- Public callers can start a session without login, so production deployments
  should keep token rate limits enabled and monitor usage.
- Rate limits are in-process. Use one API replica or add a Redis-backed limiter
  before scaling the API horizontally.
- Slot generation writes are idempotent, but run
  `scripts/ops/migrate_slot_indexes.py --apply` once if duplicate slots predate
  the unique index.
