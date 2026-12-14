# Level 1 complaint registration (simplified workflow)

Branch `feature/kavindu-level1`. A bus incident is identified by the **bus registration number** and the **incident
date**. Level 1 no longer keeps daily bus operation records, and no complaint needs a daily trip.

## What changed

| Area | Now |
| --- | --- |
| Daily records | The Level 1 entry endpoints (`/api/l1/daily-records`), service, schemas and screens are removed. Daily trips, duty tables and `complaint_duty_snapshots` stay: Admin and Level 2 use them, and older complaints keep their saved duty record. |
| Bus lookup | `/l1/bus-lookup` is a read-only vehicle lookup (`GET /api/l1/complaints/lookup/vehicle`): permit, registered owner, registered area. It describes the vehicle, not a day's trip. The old trip endpoints (`/api/l1/bus-lookup/trips`) still exist for old complaints and are not used by the form. |
| Forwarding | Needs: medium, date, bus number, responsible area, category, who it is against, severity, subject, description, and a name unless anonymous. **Not** needed: a vehicle record, a route, a trip, a driver or conductor, a duty record. |
| Unknown bus | A number that matches no vehicle is kept as reported (`vehicle_number_entered`), marked `not_found` (unverified), and the officer chooses the **responsible area** (`area_id`). When the number does match, the vehicle's registered area is always used and a chosen one is ignored. |
| Additional details | Optional, in the complainant's words, never verified, never create or change a person or vehicle: driver, conductor, owner name, route number and name, start, destination, fare, ticket number, **special notes**. Stored as nullable columns on `complaints` (migration 0015). |
| Type and category | A category is valid for a type only if linked in `complaint_category_targets`; the server rejects others (`invalid_category`). A type with no links accepts every category. The proposed taxonomy is **not** shipped in a migration; the development seeder adds it. |
| Complaint details | Shows reported details and notes, a **Vehicle** tab (no empty trip section), and the complaint's own **History** from `GET /api/l1/complaints/{id}/history`. |
| Duplicates | Match on the vehicle, or on the reported bus number when there is no record, within 30 days and by subject similarity. Rule-based, not semantic. |

## Database

Migration `0015_reported_complaint_details` (additive, reversible):

- adds nullable `reported_driver_name`, `reported_conductor_name`, `reported_owner_name`, `reported_route_number`,
  `reported_route_name`, `reported_origin`, `reported_destination`, `reported_fare` (>= 0), `ticket_number`, `special_notes`;
- relaxes `routed_has_details`: a forwarded complaint needs a vehicle **or** a reported bus number (it still needs an area
  and a Level 2 officer).

`downgrade` restores the strict rule and fails, visibly, if a complaint without a vehicle record has been forwarded since.
Nothing was dropped: no table, no column, no row. Obsolete tables (`daily_trips`, `trip_duties`, `owner_assignments`,
`complaint_duty_snapshots`) are **kept** because Admin and Level 2 depend on them and old complaints reference them.

## Reading a complaint (AI and pattern reader)

Besides the earlier fields, the reader now fills: reported conductor/driver ("the conductor named Nimal"), ticket number,
start and destination ("from Galle to Matara"), fare, location, complainant name ("my name is ..." or the email sender's
name), written dates ("15 January 2026"), and `special_notes`: a short note built only from values found in the text
(journey, time, fare, ticket). It states no event and no fault. Severity is never suggested. Unknown stays empty.

## Development data

```powershell
# read-only report of what the database holds; deletes nothing; prints the backup command to use first
python -m app.scripts.dev_data_report

# synthetic complaints, deterministic, idempotent, dry run by default
python -m app.scripts.seed_complaint_fixtures                 # shows what it would do
python -m app.scripts.seed_complaint_fixtures --confirm       # 500 complaints, 2026-01-01 to today
python -m app.scripts.seed_complaint_fixtures --count 200 --seed 7 --start 2026-03-01 --end 2026-09-30 --confirm
```

The seeder refuses unless `APP_ENV=development` and the database is local. It creates no trips, duty snapshots, audit rows
or people. Records are marked: a `synthetic_batches` row, `client_request_id` starting `fixture-`, subject starting
`[SYNTHETIC]`, fictional names, `0700xxxxxx` phones, `.invalid` emails, and unknown buses named `SYN-nnnn`.

**A clean demonstration database** is made separately instead of deleting from the shared one: create a database, set
`DATABASE_URL` to it, run `alembic upgrade head`, `python -m app.scripts.seed`, then the seeder with `--confirm`. The
shared development database still holds teammates' synthetic data and audit rows (the audit log is append-only), so no
cleanup of it is automated here.

## Not done / limits

- Nothing was deleted from the shared development database. Removal needs a person's approval and a backup first.
- The semantic duplicate service, OCR and the ML classifier are still not built (see `INTAKE.md`).
- Sinhala and Tamil sample sentences in the seeder are short templates, not reviewed by a native speaker.
- The proposed taxonomy is a proposal, not an approved classification.

## Performance Leaderboard integration (combined branch)

The leaderboard built on `feature/performance-leaderboard` (see `PERFORMANCE.md`) is merged into this branch together with
the Level 2/3 decision and rating code from `main`.

- **Migrations (one chain, one head):** main keeps `0011_complaint_withdrawn_at`, `0012_portal_suggestions`,
  `0013_performance_leaderboard`. The Level 1 migrations moved after them: `0014_complaint_intake_tables`,
  `0015_reported_complaint_details`. A database that was migrated on the old numbering (a Level 1 `0012`) is reconciled by
  taking a backup, `alembic stamp 0010`, `alembic upgrade 0013`, `alembic stamp 0015` (the Level 1 tables and columns are
  already there). A throwaway database is simpler: `alembic upgrade head`.
- **Sidebar:** Complaint management, Lookup & verification, **Performance management** (Performance Leaderboard), Recommendations.
- **Leaderboard** at `/l1/leaderboard` (`?role=conductor` opens the Conductors tab); details at `/l1/leaderboard/{personId}`.
  The table shows rank, name, registration ID, received complaints, confirmed violations, points deducted, score `n / 100` and level.
- **Dashboard** has a compact Performance Leaderboard section with Driver and Conductor shortcuts.
- **Directories** show each person's score, level and a View Performance link. They read it from the same leaderboard API
  (`person_ids` filter), so no score is worked out in the browser.
- **Complaint Details** shows a Performance Impact block only when the complaint has a real person or ledger event.
- **Level 1 is read-only:** there is no endpoint that writes a score (write methods give 404 or 405).
- **Demo data:** `seed_complaint_fixtures --confirm` then `seed_performance_demo --database sprpta_demo` (50 drivers, 50
  conductors, 500 more complaints with decisions, reversals and appeals, scores from the real engine).
- **pgvector:** the extension is only used by the AI team's RAG setup (`app/scripts/setup_ai1_local.sql`); no migration
  needs it, and the tests that need it error where it is not installed.

## Route and district from the bus number

`app/services/route_resolution_service.py` is the one place that decides which route and district apply. Manual entry,
the AI readers (text, email, image text), editing and forwarding all call it, so they cannot disagree.

`bus registration number -> registered bus -> its route -> the route's district (routes_stands.area_id) -> the district's active Level 2 officer`

- The number is normalised (case, spaces, hyphens). The prefix is never used to guess a district, route names are never
  matched to districts, and nothing is hardcoded.
- A bus's routes are its active permits' routes plus any `route_authorizations` valid on the **incident date** (historical
  assignments). Permits carry no dates, so only authorizations are dated.
- The route number is read from the route name (`297 Elpitiya - Galle`, `... (route 2)`): the table has no separate column.
- Statuses: `ok`, `invalid_number`, `vehicle_not_found`, `no_route`, `no_district`, `multiple_routes`. With `no_route` or
  `no_district` the bus's registered district is used (the earlier rule) and the officer is told. With `multiple_routes`
  the officer chooses one; if all of them are in one district the district still fills in, otherwise forwarding is refused
  (`route_ambiguous`) until a route is chosen.
- `GET /api/l1/complaints/lookup/route?number=&on=&route_stand_id=` (Level 1, read-only) returns the result.
- Saving refuses a district that differs from the route's (`district_mismatch`, 422, naming the correct one). Forwarding checks
  again, saves the verified route, and the audit entry records `area_id` and `route_stand_id`.
- If the district has no active Level 2 officer, the complaint stays in that district and Forward is refused (`no_officer`).
  Several officers in one district: the first active one by id receives it (the existing rule).
- AI: `extracted_data` gains `verified_route_stand_id`, `verified_route_number`, `verified_route_name`, `verified_area_id`,
  `verified_area_name`, `route_status`. What a complaint says about its route is only compared with the records; a conflict
  becomes a warning and the records fill the form. The AI never decides the district.
- No migration was needed: the relationships (`permits.route_stand_id`, `routes_stands.area_id`, `route_authorizations`) exist.

Limit: a bus whose permit has no route, or a route without a district, cannot be resolved from the records; there is no
invented data. In the development data every permit has a route in a district.

## Duplicate complaint detection (phase 1)

`app/services/duplicate_detection_service.py` replaces the subject-only comparison. Candidates are the same bus's complaints
registered in the last `window_days` days; each is scored from the description, incident date, time, category, route and
place (signals a complaint lacks are left out, not counted against it). The description is compared by meaning with BGE-M3
(`ai_adapter.embed`) when Ollama answers, otherwise by character and word overlap, which also works for Sinhala and Tamil;
every card says which was used. Another complaint about the same bus on another day, or about another matter, scores low.

- Limits live in `system_settings` key `duplicate_detection` (`window_days` 30, `show_from` 35, `must_decide_from` 60,
  `max_candidates` 5, `weights`, `semantic_enabled`). They are proposals checked against the Sinhala, Tamil and English cases
  in `tests/test_duplicate_detection.py`, not SPRPTA policy.
- The card offers View Existing Complaint, Link as Related Complaint, Continue as New Complaint (and "It is a duplicate").
  Nothing is merged or rejected; each decision is an audit entry (`duplicate.decide`). A close match must be decided
  before forwarding.
- No pgvector and no stored embeddings: a bus has few recent complaints, so vectors are compared in Python. A table of stored
  vectors is only worth adding once pgvector is installed and the volume needs it.
- The dashboard's "possible duplicates" filter now also requires incidents within three days of each other.

## Suggested priority and category (phase 2)

`app/services/complaint_classification_service.py` suggests a priority from configurable rules over the complaint text and its
category. The priority is the existing **severity** (Critical, High, Medium, Low), which already sets the time targets, so no
second scale or duplicate category list exists. Rules are the `priority_rules` setting in `system_settings` (defaults are
proposals, not SPRPTA policy; Sinhala and Tamil keywords are a short starting list no native speaker has reviewed). The first
matching level from Critical down wins; nothing is suggested when no rule matches.

- The reading now carries `severity_suggestion`, `severity_id`, `priority_explanation`, `priority_basis`, `safety_warning`
  and `category_explanation`. The category itself still comes from the existing reader (and the language model when enabled).
- The form fills the priority and category, shows the colours (Critical red, High orange, Medium yellow, Low green), the
  explanation and whether the officer kept or changed it. A Critical suggestion shows a safety banner; it starts no discipline.
- A change of priority is recorded as a correction on the reading (`severity_id`), like other fields.

## Bus complaint history and risk overview (phase 3)

`GET /api/l1/complaints/lookup/bus-history?number=&period=7d|30d|90d|12m|all` (Level 1, read-only) feeds the panel on the
registration page. It returns the bus's route and district, counts by status (pending, under investigation, resolved,
rejected), **confirmed violations** (a Level 2 or 3 decision found it substantiated, the same rule as the leaderboard) kept
apart from complaints that are not confirmed, the most reported category, the latest complaint date and repeat indicators.

- **Risk (Low, Moderate, High)** is worked out mainly from confirmed violations in the last `window_months`, weighted by
  severity, plus one confirmed Critical case. Many complaints alone can only reach Moderate, never High. Limits are the
  `bus_risk_rules` setting (proposals, not SPRPTA policy).
- Drivers and conductors are listed only where the performance ledger ties a confirmed violation on this bus to a verified
  person. Registering a complaint deducts nothing; points come only from the Level 2 outcome (unchanged, with its existing
  duplicate-deduction protection).
- No complainant details are returned.

## AI confidence and smart field validation (phase 4)

`POST /api/l1/complaints/verify-fields` (Level 1, read-only, saves nothing) returns a status and a reason for each field
of the form as it stands: **verified** (green, matches the registered records: bus, route, district, official category or
priority chosen by the officer), **extracted** (blue, valid but nothing confirms it), **review** (yellow, uncertain,
suggested, or a name that matches a registered person), **invalid** (red: bad mobile or email, future date, wrong
district), **missing** (gray). There are **no confidence percentages**: nothing here is calibrated, so none is invented.
Bus, route and district come only from the records. A name alone never links a driver or conductor. The panel disables
Forward while a field is red; the server's own forward checks still apply.

## Complaint tracking timeline (phase 5)

`GET /api/l1/complaints/{id}/timeline` (Level 1, read-only) returns the stages the complaint has really reached (received,
registered, forwarded, under investigation, escalated if it was, decision, action carried out, closed, or rejected with its
reason) with the time recorded on the complaint, plus its audit events in plain words. A stage that has not happened has no
time and is shown as "not yet"; nothing is estimated. While a complaint is incomplete the page says the time clock is
paused. It replaces the History tab's raw list on the complaint details page. Level 2 reasoning is not part of it.

## Deadline alerts and notification centre (phase 6)

`GET /api/l1/notifications`, `POST /api/l1/notifications/read` (`{keys}`) and `POST /api/l1/notifications/read-all` (Level 1
only). The alerts are **worked out from the complaints every time**, so one situation can never be notified twice; each has a
stable key (`kind:complaint id`). Only the read marker is stored, in the new table `notification_reads` (migration 0016, additive
and reversible; run `alembic upgrade head`). Alerts: a portal submission waiting for the Level 1 check (due soon, then overdue),
an incomplete case waiting for details, a stale draft, and a case this officer entered that has passed its Level 2 or 3 time
target (the same due-date rule as the Level 2 board). Deadlines are the `l1_alert_rules` setting
(`portal_soon_hours` 18, `portal_due_hours` 24, `incomplete_after_days` 7, `draft_after_days` 3, `forwarded_overdue`): proposals,
not SPRPTA policy. The bell in the side panel shows the unread count, the 50 most urgent alerts (overdue first), a link to each
complaint, mark as read and mark all as read; it refreshes every minute. An alert changes nothing about a complaint.

## Voice complaints (phase 7)

`POST /api/l1/analysis/voice` (Level 1, multipart `file` and `consent`) turns a recording into text with faster-whisper and then
reads that text like a typed complaint. The officer checks the transcript, then uses "Analyze Extracted Text" (the same path
as image text); nothing is saved by this call.

- **Consent:** the caller must have agreed to be recorded; without `consent=true` nothing is read (422).
- **Validation:** MP3, M4A, WAV, OGG or WebM by the file's own bytes (not its name), at most 25 MB, at most
  `WHISPER_MAX_SECONDS` (600) long, and it must contain speech.
- **Retention:** the recording is written to a temporary folder, read once and deleted, also on errors. Only the text the
  officer analyses is kept, as the complaint's own text. The audit log records `voice.transcribe` with size, language and
  length, never the audio or the words.
- **Privacy:** recognition runs on this server; nothing is sent elsewhere and no model is downloaded at request time.
- **Not set up yet on this machine:** the library (`pip install faster-whisper`) and a model already on disk are needed, and
  `WHISPER_MODEL` must point to it (optional `WHISPER_DEVICE`, default cpu). Until then `/api/l1/analysis/status` reports
  `voice_transcription: not_configured`, the screen says so, and the endpoint answers 503. Sinhala and Tamil accuracy has not
  been measured here; the transcript always carries a warning that names, numbers and bus plates can be misheard.
