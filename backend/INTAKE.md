# Level 1 AI intake: status and API

Branch: `feature/kavindu-level1` (the approved Level 1 branch; nothing was pushed). The intake reads a complaint source
and returns a **suggestion**. It never registers, rejects, forwards or closes a complaint.

## What exists

| Area | State |
| --- | --- |
| Text intake (`POST /api/l1/intake/text`) | **Working, tested.** Original kept, normalised copy read, stored as extraction version 1. |
| Email intake (`POST /api/l1/intake/email`, `.eml` upload or pasted `raw`) | **Working, tested.** Received date kept apart from the incident date; repeats refused (409) by Message-ID and by content hash. Attachments are listed, not read. |
| Read back / re-analyse / corrections (`GET /{id}`, `POST /{id}/reanalyze`, `POST /{id}/feedback`) | **Working, tested.** Re-analysis adds a version; corrections are stored apart and survive it. |
| Language model extraction (Qwen3 via Ollama) | **Code written, tested only against a simulated model.** Off by default (`AI_EXTRACTION_ENABLED=false`). Never run against a real Ollama here. |
| Pattern reader (the fallback and the default) | **Working, tested.** Not a trained model. No confidence scores are produced. |
| Stateless preview endpoints (`/api/l1/analysis/*`) | Working; used by the current New Complaint screen. Not stored. |
| Link an intake to a complaint (`POST /api/l1/intake/{id}/link`, `GET /api/l1/intake?complaint_id=`) | **Working, tested.** Own intakes only, only to a draft or incomplete complaint, once. |
| Capability status (`GET /api/l1/analysis/status`) | **Working, tested.** `capabilities` reports available / disabled / unavailable / not_configured per feature; no addresses returned. |
| Forward preview (`GET /api/l1/complaints/{id}/forward-check`) | **Working, tested.** Read-only; uses the same rules as Forward. |
| Complaint history (`GET /api/l1/complaints/{id}/history`) | **Working, tested.** Audit events of that complaint only, paged. |
| Driver / conductor directory (`GET /api/l1/complaints/lookup/directory`) | **Working, tested.** Read-only, name or mobile search. |
| Audit | `intake.analyze`, `intake.reanalyze`, `intake.correct` are written to `audit_log`. |

## Not built yet (missing)

- **Image OCR intake**: needs Tesseract + OpenCV (neither is installed here). `/api/l1/analysis/image` answers 503 honestly. Stored originals, orientation/denoise steps and OCR confidence are not done.
- **Machine-learning classifier** (TF-IDF + Logistic Regression): scikit-learn, pandas, numpy, joblib are not installed and there is no labelled dataset. Category suggestion is a word-list match with the matched words shown.
- **Semantic duplicate detection**: needs the `pgvector` extension (not available in this PostgreSQL 18 install) and BGE-M3 through Ollama. The existing duplicate check (`/api/l1/complaints/{id}/duplicates`) still works.
- **Official duty lookup by date and bus number as `/api/l1/daily-trips`**: the existing `/api/l1/bus-lookup/trips` already does this; no new endpoint was added.
- The attachment-malware scan, retention rules, rate limiting for intake, mailbox synchronisation (needs organisational approval), and all AI evaluation (OCR CER, F1, Recall@K): nothing measured, so no figures are claimed.

## Settings (`backend/.env`)

```
AI_EXTRACTION_ENABLED=false
AI_BASE_URL=http://127.0.0.1:11434
AI_CHAT_MODEL=qwen3:4b
AI_TIMEOUT_SECONDS=60
```

Names match the AI team's branches (`feature/dinuka-ai2`, `feature/visal-ai1`), which hold an `ai_adapter.py` that is not
in this branch; reconcile the two when those merge.

## Response (`IntakeOut`)

`intake_id`, `source_type`, `processing_status` (`completed` | `partial` | `failed`), `detected_language`
(`en` | `si` | `ta` | `mixed` | `unknown`), `review_required` (always true), `extraction_version`, `extracted_data`,
`missing_fields`, `conflicting_fields`, `field_sources` (quoted source words), `confidence_scores` (null: none exist),
`warnings`, `engine`, `model_version`, `verification_status` (always `unverified`; duty verification is a separate step),
`original_text`, `source_meta`, `corrections` (latest officer value per field) and `complaint_id`.

## Safety rules in the code

- Every bus number, date, time, fare, phone and email from the model must be written in the complaint, or it is dropped.
- A category must be an official, active category; otherwise it is dropped.
- The model's answer must match a strict schema (`extra=forbid`); anything else falls back to the pattern reader with a warning.
- The complaint text is sent inside `<complaint>` tags and the prompt says it is data; the model has no database access and no tools.
- Another officer's intake returns 404.
- Database change: migration `0011` adds `complaint_intakes`, `complaint_ai_extractions`, `complaint_ai_feedback` (additive only).
