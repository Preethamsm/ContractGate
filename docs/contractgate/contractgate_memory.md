# ContractGate - Project Memory (living file)

> Purpose: persistent context for the AI agent and for you. Read this file at the start of every session. Update it at
> the end of every session. Keep it short and factual. Do not store secrets here.

## 1. Project in one paragraph
ContractGate loads CSV data into PostgreSQL, validates it against versioned YAML data contracts, loads passing rows to
`clean`, sends failing rows to `quarantine.rejected_rows` with reasons, records run metrics in `ops`, and fails GitHub
pull requests that make breaking contract changes (`contractgate diff`). A Power BI report shows data health.
Specs live in `docs/SPEC.md` and `docs/contractgate/` (prd, architecture, rules, phases, design).

## 2. Current status
| Item | State |
|---|---|
| Current phase | Phase 3 packaged, GitHub verification pending |
| Last completed step | Phase 1 merged at 55838eb |
| Next step | Confirm Phase 2 merged and run phase3.cmd |
| Blockers | none |
| Last session date | 2026-12-24 |

Phase checklist: [x] 0 Setup  [x] 1 Foundations  [x] 2 Engine  [ ] 3 Gate  [ ] 4 Polish and BI

## 3. Fixed decisions (do not change without asking)
- Python 3.11; psycopg 3; pydantic v2; PyYAML; Typer; pytest; ruff.
- PostgreSQL 16 in Docker Compose. Schemas: `raw`, `clean`, `quarantine`, `ops`.
- One generic `quarantine.rejected_rows` table (row as JSONB).
- Contract versions use semver; breaking change requires a major bump.
- Idempotency key: file sha256 + table + contract version.
- Synthetic dataset (plants, orders, production), seeded, with `manifest.json` of injected defects.
- CI: GitHub Actions, Postgres service container, `fetch-depth: 0`.
- Non-goals: UI, streaming, orchestration, auto-fix, other databases.

## 4. Commands (keep accurate)
```
docker compose up -d                       # start Postgres
make datagen                               # generate sample CSVs (seeded)
make schema                                # apply db/schema.sql
make load-clean / make load-dirty          # contractgate load examples
make test                                  # ruff + pytest
contractgate validate-contracts
contractgate diff --base-ref origin/main
```

## 5. Conventions
- Tests first; every rule R1 to R10 has a test.
- Branch per phase; PR to `main`; Conventional Commits.
- Identifiers from contracts validated and quoted with `sql.Identifier`.
- All CSV values read as strings; empty string becomes None.
- Never catch a bare exception and continue.
- After each phase: run tests, break one rule on purpose, read the diff, update this file.

## 6. Decision log (summary; details in docs/DECISIONS.md)
| Date | Decision | Reason |
|---|---|---|
| - | - | - |

## 7. Known issues and TODOs
- [ ] (none yet)

## 8. Manual tasks (agent cannot do these)
- [ ] Create GitHub repo; enable Actions; set branch protection requiring `contractgate-ci / check`.
- [ ] Build the Power BI report (Windows) from the `ops.v_*` views; save screenshots to `docs/screenshots/`.
- [ ] Run everything locally; fix Docker or port issues.
- [ ] Review every module; be able to explain the engine, the diff rules and the transaction design.
- [ ] Record demo PRs (one red, one green).

## 9. Interview talking points (fill in as you build)
- Why contracts in YAML and in CI:
- Why quarantine instead of drop:
- How idempotency works:
- What counts as a breaking change:
- One bug I hit and how I fixed it:
- What I would improve next:

## 10. Session log
| Date | What was done | What is next |
|---|---|---|
| - | - | - |

2026-12-24 • ContractGate repo. 29 tests passed on Python 3.12. PostgreSQL 16.2 standalone accepted schema twice. Docker Desktop reports missing virtualization. See README for preview commands.
2026-12-24 • Phase 1 merged, Docker healthy, Phase 2 branch synchronized. Engine verified with PostgreSQL 16.2, 43 tests passed. See README for demo.
Phase 2 reported done. Phase 3 checked locally. Confirm merge, required status check and both PRs on GitHub.
