# Hosting the Media Studio on an Azure VM (nginx + systemd + PostgreSQL)

A recipe for serving this branch's Media Studio from a checkout on a Linux VM, behind
nginx, with its data in PostgreSQL. It runs **next to** any release-based deploy
tooling the VM already has; it does not replace it.

```
browser ──► nginx :80 ──┬─ /            static  frontend/roizor-studio/dist (copy)
                        └─ /api/media   proxy → 127.0.0.1:8010
                                         python -m demo.media_api.server --port 8010
                                                │  (gradient-main-api.service)
                                                ▼
                                         PostgreSQL  (URL fetched from Key Vault at start)
```

## Files

| File | Purpose |
| --- | --- |
| `gradient-main-api.service.in` | systemd unit template: runs the API from the checkout, sandboxed (read-only filesystem except the checkout, no new privileges, other services' config/data and the operator's keys hidden). |
| `gradient-main-api.postgres.conf.in` | Drop-in that switches the unit to PostgreSQL and fetches the URL at start. Remove it to fall back to SQLite. |
| `keyvault_env.py` | The `ExecStartPre` helper: reads one Key Vault secret via the VM's managed identity and writes it to a `0600` file under `/run`. Never prints it. |
| `render.sh` | Fills the `@PLACEHOLDERS@` of the two templates. Installs nothing. |
| `../../scripts/migrate_sqlite_to_pg.py` | One-off, idempotent, single-transaction copy of the SQLite state into PostgreSQL. Dry run by default. |
| `../../config/media-postgres.env.example` | The two environment variables, for local development. |

## Setup

1. **Build** (as the service user, in this checkout):
   ```bash
   uv sync --frozen --group demo
   (cd frontend/roizor-studio && npm ci && npm run build)
   ```
   Copy `frontend/roizor-studio/dist` to a root-owned, world-readable folder for nginx
   (nginx cannot read inside a private home directory).

2. **Install the helper and render the units:**
   ```bash
   sudo install -o root -g root -m 0755 deploy/vm/keyvault_env.py \
        /usr/local/bin/gradient-main-keyvault-env
   APP_DIR="$PWD" KEY_VAULT=<vault-name> deploy/vm/render.sh /tmp/units
   ```
   Review `/tmp/units`, adjust the `InaccessiblePaths=` line to the other services on
   your VM, then copy `gradient-main-api.service` to `/etc/systemd/system/` and
   `gradient-main-api.service.d/postgres.conf` to
   `/etc/systemd/system/gradient-main-api.service.d/`.

3. **Start on SQLite first (optional)** by installing only the unit:
   `sudo systemctl daemon-reload && sudo systemctl enable --now gradient-main-api`.

4. **Move the data to PostgreSQL.** The tables `objects`, `events` and
   `assistant_outbox` must already exist; the runtime only verifies them
   (see `docs/media/ASSISTANT_AZURE_CONNECTION_REVIEW.sql`). Then:
   ```bash
   sudo systemctl stop gradient-main-api
   cp -p runs/media-studio/studio.sqlite3 ~/studio.sqlite3.pre-pg      # rollback copy
   python scripts/migrate_sqlite_to_pg.py                              # dry run
   # fetch the URL to a private tmpfs file, apply, then delete the file:
   GRADIENT_KEY_VAULT=<vault-name> python3 deploy/vm/keyvault_env.py /dev/shm/pg.env
   .venv/bin/python -I scripts/migrate_sqlite_to_pg.py --apply --env-file /dev/shm/pg.env
   rm /dev/shm/pg.env
   # install the postgres.conf drop-in from step 2, then:
   sudo systemctl daemon-reload && sudo systemctl start gradient-main-api
   curl -s http://127.0.0.1:8010/api/media/health     # "database_backend":"postgresql"
   ```

5. **Point nginx at it.** In the server block that serves the site, change two lines
   and `sudo nginx -t && sudo systemctl reload nginx`:
   ```nginx
   root /path/to/the/copied/dist;           # static files
   location /api/media { proxy_pass http://127.0.0.1:8010; ... }
   ```
   `main`'s API trusts the upstream `Origin: http://127.0.0.1:5173` (see
   `local_origin` in `demo/media_api/app.py`), so keep any existing rule that rewrites
   the browser's Origin to that value, and keep any source-IP allow-list.

## Rollback

```bash
sudo rm /etc/systemd/system/gradient-main-api.service.d/postgres.conf
sudo systemctl daemon-reload && sudo systemctl restart gradient-main-api   # back on SQLite
```
Rows created in PostgreSQL after the switch exist only there. Restore the previous
nginx `root` / `proxy_pass` to point the site back at the old backend.

## Things to know

- **Shared database.** If another app version already uses the same PostgreSQL
  database, both read and write the same `objects`/`events` rows. Check that the
  versions read each other's rows before sharing.
- **Files stay on disk.** Only metadata lives in PostgreSQL. Job outputs and dataset
  snapshots stay under the checkout's `runs/`, so rows written by another host point at
  files this service cannot see.
- **Identity.** The Studio's demo identity is email-only and is not authentication.
  Keep the site behind a source-IP allow-list or a VPN.
- **Backups.** PostgreSQL holds your data now; make sure the database has working
  backups before relying on it.
- **No secrets in git.** The Key Vault name is passed to `render.sh`; the URL is only
  ever fetched at runtime into `/run`.
