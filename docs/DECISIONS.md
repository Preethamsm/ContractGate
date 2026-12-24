# Phase 1 decisions

- Run validation independently of the database so contributors can inspect files even when Docker is unavailable.
- Reject duplicate YAML keys because a silent override can disable a rule.
- Compare expected errors against an independently specified manifest. Count one rejected record even if several fields fail. For BI totals use run-level counts. Summing across reason categories double counts records.
- Separate a fixed fixture date from a current UTC demo date to keep tests reproducible.
- Expose PostgreSQL on loopback port 5433 to avoid clashes with a local server on 5432.

## Phase 2
- Read one immutable input snapshot to keep the hash consistent with validated bytes. This trades memory for simplicity on bounded demo files.
- Use transaction-level locks per table before looking up prior successes. Concurrent retries wait for the previous writer to commit.
- Use COPY for raw text and parameterized upserts for clean records. The clean savepoint protects prior versions during threshold rejection.
- Use a separate database per integration test. Existing data and user credentials stay local.

## Phase 3
Compare the PR base SHA to the merge tree. Retain check.yml to avoid duplicate job names. Isolate comment permission in a job without repository checkout. Reject whole-table deletions as an explicit conservative policy since a removed contract cannot declare a major bump. Ignore YAML formatting. Treat changed regex patterns as breaking because containment is not inferred.
