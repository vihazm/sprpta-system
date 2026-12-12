# Driver and Conductor Performance Leaderboard

A complaint-based performance indicator for registered drivers and conductors, shown read-only to Level 1 officers
at `/l1/leaderboard`. The demonstration rules are **not an official SPRPTA policy**.

## How a score is made

```
score = max(0, min(100, base_score - sum(active approved deductions)))      base_score = 100
```

* `performance_events` is the **authoritative, append-only ledger** (a database trigger rejects UPDATE and DELETE).
* `performance_profiles.current_score` is only a **projection**: every write path recalculates it from the ledger,
  and `performance_service.rebuild_projections()` recomputes all of them. Nothing edits a score directly, and there
  is no endpoint that sets one.
* The rules are a **versioned policy** (`performance_scoring_policies` + `performance_scoring_rules`). Exactly one is
  active (partial unique index). Every event stores the policy and rule it used, so old events stay explainable.
  Deterministic table lookups only: no AI or machine learning.
* Only events effective on or after the policy's `period_start` (default 2026-01-01) count. A reversal follows the
  event it reverses.
* Date filters on the API (`start_date`, `end_date`) change the **reported counts only**, never the score or rank.

### Demonstration policy v1 (mapped to the real Level 2 action types)

| Approved action (`case_decisions.action`)        | Rule              | Points |
|--------------------------------------------------|-------------------|-------:|
| not substantiated / `no_action`                  | no deduction      | 0 |
| `warning`, severity Low (rank 4)                 | verbal warning    | 2 |
| `warning`, severity Medium (rank 3)              | written warning   | 5 |
| `warning`, severity High or Critical (rank 1-2)  | formal notice     | 8 |
| `fine`                                           | approved fine     | 10 |
| `suspension`                                     | serious violation with approved suspension | 20 |
| `legal_action`                                   | critical violation with licence or permit action | 30 |

Received, investigating, withdrawn and dismissed complaints take nothing off (they are never ledger deductions).
A `warning` with no severity on the complaint takes the gentlest warning rule. Bands (`band_limits` in the policy):
90-100 Excellent, 75-89 Good, 60-74 Satisfactory, 40-59 Needs Improvement, 0-39 Critical. "Requires review" is a
score under `review_below` (60).

## When a deduction is recorded

All of these must hold (`performance_service._desired`):

1. The decision is final: the Level 2 solution document exists (`complaints.decided_at` is set). For an escalated
   case that is the Level 3 decision; a draft decision or an escalation deducts nothing.
2. The complaint is against a **driver** or **conductor** (`complaint_target_types.code`).
3. `subject_person_id` is a registered, active person **of that same role**. A bus number, a date, an AI-extracted
   name, a Special Note, `subject_person_text`, a similar name or a historical assignment is never enough.
4. The outcome is confirmed (substantiated or partly substantiated, the same as the existing rating counts) and an
   approved action has a rule with points.

If (3) fails the outcome stays on the decision and a `pending_attribution` event (no person, counts for nobody) is
written. `resolve_attribution` (or an appeal that moves the complaint, `l3_appeal_service`) names the verified
person; an `attribution` event then references the pending one. Driver and conductor are scored independently (one
profile per person and role). One decision has one action, so the most severe matching rule applies and nothing stacks.

### Event types

`deduction`, `zero_outcome` (confirmed nothing to deduct, kept for the record), `pending_attribution`, `attribution`,
`reversal` (negative points, `reversal_of_event_id` set). A correction, an appeal or an overturned decision calls
`sync_complaint`, which compares the complaint with its live events and writes reversals plus new events; rows are
never deleted. Idempotency: a unique `idempotency_key`, one reversal per event, one attribution per pending event,
and `sync_complaint` writes nothing when the live events already match. Concurrency: the complaint row and the
affected profiles are locked (`FOR UPDATE`, profiles in id order) before writing.

Every event is audited (`audit_log` actions `performance.deduction`, `.zero_outcome`, `.pending_attribution`,
`.attribution`, `.reversal`, `.profile_init`, `.projection_rebuild`) in the same transaction as the event.

## Existing infrastructure reused (no second rating system)

`people`, `complaints`, `complaint_target_types`, `severities`, `case_decisions`, the Level 2 / Level 3 decision and
appeal services and the append-only `audit_log` are reused as they are. The older Level 3 **staff rating** (`rating_service`, `rating_snapshots`, `rating_appeals`, rolling 12 months, also
covers SPRPTA staff and commendations) is a separate, existing feature and is left as it is; the appeal flow it uses
is the one that triggers reversals here. The leaderboard's schema is the one the task specified, so the two scores
can differ by design (different formula and window). Unifying them is a policy decision for SPRPTA.

## Shared modules changed (minimal)

* `app/services/l2_case_service.py`: one call, `performance_service.sync_complaint(...)`, right after
  `rating_service.record_snapshot` in `create_solution_document` (same transaction).
* `app/services/l3_appeal_service.py`: one call after an appeal's correction or re-link in `resolve`.
* `app/main.py`: registers the router. `app/models/__init__.py`: exports the models.
* Frontend: `lib/roles.ts` (nav item), `components/l1/dashboard/DashboardView.tsx` (overview section).

## API (Level 1 only, read-only, `Cache-Control: no-store`)

| Route | Notes |
|---|---|
| `GET /api/l1/performance/overview` | four card figures, band counts, pending attributions, active policy, areas |
| `GET /api/l1/performance/leaderboard` | `role` (driver/conductor), `search`, `area`, `performance_band`, `page`, `page_size` (max 100), `sort` (rank, score_asc, name, complaints, violations), `start_date`, `end_date`. Equal scores share a rank (`RANK()`); ties order by name then id. |
| `GET /api/l1/performance/people/{id}` | score, band, rank, counts (received / pending / confirmed / dismissed), effective actions, chart, policy |
| `GET /api/l1/performance/people/{id}/history` | the ledger incl. reversals, paged |
| `GET /api/l1/performance/people/{id}/complaints` | outcomes only, never reasoning or notes |
| `GET /api/l1/performance/complaints/{id}/impact` | the "Performance Impact" state of one complaint (extra read) |

## Data

Migration `0013_performance_leaderboard` (after `0012_portal_suggestions`): four new tables, the append-only trigger,
policy v1 with its rules, and a profile at 100 for every active driver and conductor. Additive and reversible.

Demo data: `python -m app.scripts.seed_performance_demo` (database `sprpta_demo_performance`, created if missing; the
name must start `sprpta_demo`). 50 drivers + 50 conductors, 500 complaints from 2026-01-01 to today, mixed statuses,
reversals, appeals, pending attributions, people with no complaints. Same seed gives the same data on the same day.

## Limits (also shown in the UI)

The score reflects confirmed complaint outcomes only. There is no trip or exposure data, so people who work more can
collect more complaints; the screens do not invent exposure. It is one input for officers, not a ranking contest.

## Not on this branch yet

The Driver and Conductor Directories and a Level 1 complaint-details page belong to the Level 1 feature branch. The
read-only `PersonnelPerformanceDetails` and `ComplaintPerformanceImpact` components are ready to mount there, and
`components/l1/performance/format.ts: complaintHref` switches the "View Complaint" links on.
