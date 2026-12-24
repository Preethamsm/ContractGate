# Phase 1 decisions

- Run validation independently of the database so contributors can inspect files even when Docker is unavailable.
- Reject duplicate YAML keys because a silent override can disable a rule.
- Compare expected errors against an independently specified manifest. Count one rejected record even if several fields fail. For BI totals use run-level counts. Summing across reason categories double counts records.
- Separate a fixed fixture date from a current UTC demo date to keep tests reproducible.
- Expose PostgreSQL on loopback port 5433 to avoid clashes with a local server on 5432.
