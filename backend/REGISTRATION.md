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
| Additional details | Optional, in the complainant's words, never verified, never create or change a person or vehicle: driver, conductor, owner name, route number and name, start, destination, fare, ticket number, **special notes**. Stored as nullable columns on `complaints` (migration 0012). |
| Type and category | A category is valid for a type only if linked in `complaint_category_targets`; the server rejects others (`invalid_category`). A type with no links accepts every category. The proposed taxonomy is **not** shipped in a migration; the development seeder adds it. |
| Complaint details | Shows reported details and notes, a **Vehicle** tab (no empty trip section), and the complaint's own **History** from `GET /api/l1/complaints/{id}/history`. |
| Duplicates | Match on the vehicle, or on the reported bus number when there is no record, within 30 days and by subject similarity. Rule-based, not semantic. |

## Database

Migration `0012_reported_complaint_details` (additive, reversible):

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
