# Phase 16 verification

These checks are local preflight evidence, not a production-capacity certification.

## Browser journey and basic accessibility smoke

Install the optional browser test dependency and Chromium once:

```sh
python -m pip install -r verification/requirements.txt
python -m playwright install chromium
```

Start the Django API and Vite UI, then run:

```sh
python verification/browser_e2e.py
```

The script creates a uniquely named temporary manager, employee, team and task, signs into the browser, verifies the task and report export links, creates a task-assignment automation rule through the manager UI, confirms automation management is hidden from the employee, scans the automation view with axe-core, checks control names, captures a screenshot, and removes the disposable fixture including its generated test audit rows. Set `WORKSPHERE_FRONTEND_URL`, `WORKSPHERE_CHROME_PATH` or `PHASE16_SCREENSHOT` to override defaults. Anonymous session/refresh requests return 401 during initial session restoration; the script records these known authentication probes and rejects other failed responses or JavaScript errors.

## Read-only load smoke

With the API running, run:

```sh
python verification/load_smoke.py
```

It sends concurrent GET requests only to `/api/v1/health/` and reports throughput, median and p95 latency. Use `WORKSPHERE_HEALTH_URL`, `LOAD_SMOKE_REQUESTS` and `LOAD_SMOKE_WORKERS` to change the target and sample size. This short smoke is not a substitute for workload modelling or a production load test.

## Other acceptance checks

- `cd backend && python manage.py test`, `python manage.py check` and `python manage.py makemigrations --check --dry-run`
- `cd frontend && npm test && npm run build`
- GitHub Actions runs PostgreSQL migrations and a custom-format `pg_dump` / `pg_restore` into an isolated database. Run this workflow on GitHub to verify its current hosted environment; no remote workflow was triggered from this local-only session.
- Dependency advisories require current package-index access. Run `npm audit` and `pip-audit -r backend/requirements.txt` in CI or another approved networked environment.
