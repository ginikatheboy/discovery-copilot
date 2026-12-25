Legacy Integration Questions

When a customer has a custom or undocumented system, uncover hidden constraints before committing to a timeline.

Access: Is there an existing API, database view, webhook, or scheduled CSV export we can read from?

Documentation: Who actually built or maintains the system today, and are they available for a scoping call?

Data quality: How clean are the records—are there duplicates, missing IDs, or inconsistent formats?

Safety: Is there a staging or read-only replica so we never risk touching production data?

Limits: Are there rate limits, maintenance windows, or batch-only sync rules?

Fallback: If live integration stalls, can we start with a manual export to validate value first?
