# 0004. Postgres run queue, human review and idempotent sending

Date: 2026-12-16. Status: accepted.

## Decision
- `runs` table is the queue: the worker claims with `FOR UPDATE SKIP LOCKED`, a lock expiry lets another worker take over a run whose worker died.
- The API never runs model work. Create run (Idempotency-Key header), read results, submit review; the worker does the rest.
- Review is a LangGraph `interrupt()`. Rejections and edits with a note are stored as style memory (`PostgresStore`, namespace `style`) and given to the writer on later drafts.
- Account memory (`accounts/<domain>`) keeps the profile for 30 days; a second run on the same company skips research and enrichment.
- Sending is idempotent: `sent_emails` has the run id and domain as the primary key; a resumed or retried send is a no-op.
- Each run has a budget (default $5); every model call is charged to the run, and the next call is refused once the budget is spent.

## Consequences
- One run per worker at a time; more workers give more runs in parallel. Leads inside a run fan out in parallel.
