# Deploy FindIt 2.0 on PythonAnywhere

The app requires Python 3.12, SQLite with FTS5, HTTPS, and a persistent secret. Keep the database, photos, and settings outside the checkout and the static mapping. Deploy only after the target branch is available for the account to fetch.

## Preflight and backup

Stop writers during migration. For an existing deployment, disable the web app in the Web tab and save the current WSGI configuration, checkout commit, database, and uploads. Use SQLite’s backup API to capture committed WAL state.

```bash
set -euo pipefail
umask 077
cd /home/finditsdsu/FindIt-SDSU
test -z "$(git status --porcelain)"
db=/home/finditsdsu/private/findit.sqlite3
uploads=/home/finditsdsu/private/uploads
py=/home/finditsdsu/.virtualenvs/findit/bin/python
backup="/home/finditsdsu/private/backups/findit-2-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$backup"
git rev-parse HEAD > "$backup/previous-commit.txt"
cp /var/www/finditsdsu_pythonanywhere_com_wsgi.py "$backup/wsgi.py"
"$py" - "$db" "$backup/findit.sqlite3" <<'PY'
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

with closing(sqlite3.connect(Path(sys.argv[1]).as_uri() + "?mode=ro", uri=True)) as source:
    source.execute("CREATE VIRTUAL TABLE temp.preflight USING fts5(value)")
    with closing(sqlite3.connect(sys.argv[2])) as target:
        source.backup(target)
        assert target.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert not target.execute("PRAGMA foreign_key_check").fetchall()
PY
if [ -d "$uploads" ]; then cp -a "$uploads" "$backup/uploads"; fi
printf 'Backup saved in %s\n' "$backup"
```

For a fresh installation, create the private directory and a Python 3.12 virtualenv. Use the production-only secret setup helper in `deployment/create_private_settings.py` or set a generated `SECRET_KEY` in a mode-600 private settings JSON file. `PRESENTER_PASSWORD_HASH` is optional for legacy access.

## Migrate and configure staff

```bash
git fetch origin phase-2-final
git switch phase-2-final || git switch --track -c phase-2-final origin/phase-2-final
git merge --ff-only origin/phase-2-final
"$py" -m pip install -r requirements.txt
FINDIT_DB_PATH="$db" "$py" -m app.init_db --no-demo
FINDIT_DB_PATH="$db" FINDIT_UPLOAD_DIR="$uploads" "$py" - <<'PY'
from app.storage import SCHEMA_VERSION, SQLiteStore

with SQLiteStore().connection() as db:
    assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    assert not db.execute("PRAGMA foreign_key_check").fetchall()
    db.execute("INSERT INTO report_search(report_search,rank) VALUES ('integrity-check',1)")
PY
cp deployment/pythonanywhere_wsgi.py /var/www/finditsdsu_pythonanywhere_com_wsgi.py
```

If no named staff account exists, run `FINDIT_DB_PATH="$db" "$py" -m tools.create_staff "Staff Name" staff-address` with the authorized reviewer's actual address. It prompts privately for the password and refuses to reassign an existing email. The migration deliberately leaves legacy contacts and guest reports unowned by newly created accounts. It also preserves historical Returned statuses without creating new handover events.

## Reload and verify

Set the source and working directory to `/home/finditsdsu/FindIt-SDSU`, the virtualenv to `/home/finditsdsu/.virtualenvs/findit`, and the `/static/` mapping to the checkout’s `app/static`. Turn on HTTPS enforcement. Verify that demo mode is off. Re-enable and reload the site.

```bash
base=https://finditsdsu.pythonanywhere.com
for path in / /items /locations /sign-in /resources /claims/track; do
  curl --fail --silent --show-error --output /dev/null "$base$path"
done
curl --silent --show-error --head "$base/account"
curl --silent --show-error --head "$base/admin"
```

The last two requests should redirect an anonymous visitor to sign-in. As an authorized user, verify staff enumeration and the new analytics against the intended production data. Run report, receipt, claim, and handover write tests in an isolated staging database. Leave real department participation unpublished until the operating arrangement has been confirmed.

## Rollback

Stop writes. Take a separate backup of the failed release database and uploads before restoring the previous version. Match the previous checkout commit, WSGI configuration, database schema, and upload set from the preflight backup. Reconcile any live records created after migration before routing traffic to the restored release.
