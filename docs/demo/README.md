# Phase 3 demonstration

First merge Phase 3 after CI passes. Require the check job of contractgate-ci on main in GitHub branch protection, with no bypass for the demo account if enforcement is being demonstrated. Use a clean working tree in Command Prompt. Do not merge the demonstration PRs. Each branch starts from the same main.

## 1. Rename a column with an insufficient bump

~~~cmd
git switch main
git pull --ff-only origin main
git switch -c demo/breaking-rename
copy /Y docs\demo\breaking.yaml contracts\plants.yaml
.venv\Scripts\contractgate.exe diff --base-ref origin/main
echo %ERRORLEVEL%
git add contracts/plants.yaml
git commit -m "test: demonstrate incompatible plant rename"
git push -u origin demo/breaking-rename
~~~

Expect exit code 1. Open a PR to main. Capture the failed check and comment, then close without merging. Changing city to location removes an existing field. A minor version bump is insufficient.

## 2. Add a nullable region with a minor bump

~~~cmd
git switch main
git switch -c demo/compatible-region
git apply --check docs/demo/compatible.patch
git apply docs/demo/compatible.patch
.venv\Scripts\contractgate.exe diff --base-ref origin/main
echo %ERRORLEVEL%
git add contracts/plants.yaml datagen/generate.py db/schema.sql
git commit -m "test: demonstrate optional plant region and matching migration"
git push -u origin demo/compatible-region
~~~

Expect exit code 0. Open the second PR and capture a green check. The patch includes compatible.yaml plus the matching producer and SQL changes so integration tests exercise the new column. Close the PR and return to main with git switch main.

The workflow compares the checked-out PR merge result with the exact base SHA. A failed comparison blocks the check before the database stage. Same-repository PRs get a best-effort bot comment. The step summary remains available if comment permissions are unavailable. Make only the check job required. This is a contract-version policy, not proof that downstream consumers have migrated.
