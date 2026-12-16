# Ember & Bun restaurant ordering

A Next.js App Router storefront and staff workspace backed by FastAPI and PostgreSQL. Guests can order pickup, preorder before arrival, or join a seated visit by scanning a table QR and entering its visit code. Staff share one bill per order and send each accepted round to the kitchen exactly once.

## Open the app

| Destination | URL |
|---|---|
| Guest menu and checkout | http://localhost:3000 |
| Staff workspace and till | http://localhost:3000/staff |
| Interactive API reference | http://localhost:3000/api/docs |
| Migration and database readiness | http://localhost:3000/api/ready |

The development restaurant uses PKR, two decimal places, Asia/Karachi, zero tax, all-day ordering and tables 7 and 8. In **Staff → Menu**, managers can find a dish by photo, name or category and edit its price, photo, description and availability. **Staff → Settings** contains opening hours, table setup and billing settings. Pickup and seated parties pay at the till. Preorders start cooking when staff seat the party.

## Start on Windows

The development menu includes 24 items across Best deals, Burgers, Main course, Sliders, Sides, Shakes and Drinks. To publish a fixed-price bundle, open **Staff → Menu → Deals → Add deal**. Enter the name, price and included items, select a photo, then save. Guests can order it from **Best deals**. Edit the deal to change availability or archive it.

The native development runner uses a project-local PostgreSQL cluster bound to loopback. For a fresh checkout, install Node 24 and uv, then run these setup commands once from the repository root.

```powershell
npm.cmd ci --include=optional
uv venv --python 3.13 .venv
uv pip install --python .venv/Scripts/python.exe -r apps/api/requirements.txt
```

For subsequent starts, open the menu at http://localhost:3000 if the services are already running. To start the API, run:

```powershell
.venv/Scripts/python.exe scripts/local.py serve
```

If the website is offline, run `npm.cmd run dev` in a second terminal. Repeating the API command while it is healthy prints its status and exits. To repair a missing `pg_ctl.exe`, run `npm.cmd install --include=optional` from the repository root. For the optimized build use `npm.cmd run build` followed by `npm.cmd start`.

The first start migrates PostgreSQL, seeds the development menu and creates the staff username `manager`. The generated password is the `manager` field in the private file `.local/development.json`. Use the same Windows account for subsequent starts. PostgreSQL listens on port 55432, FastAPI on 8000 and Next.js on 3000.

## Start with Docker Compose

```sh
node scripts/compose-env.mjs
docker compose up --build -d
```

The first command creates a private `.env` and refuses to overwrite an existing one. Use username `manager` with the generated `MANAGER_PASSWORD`. Compose runs a migration and provisioning job before starting the API. The web service exposes the same public origin for pages, API commands and event streams. The backup service creates a custom-format schema archive daily in the `backups` volume.

To add a named staff account on Windows, run `.venv/Scripts/python.exe scripts/local.py staff --username sam --role foh`. In Compose, use the maintenance container. Both commands prompt for a password.

```sh
docker compose run --rm migrate sh -c 'unset INITIAL_STAFF_PASSWORD; DATABASE_URL="$MIGRATION_DATABASE_URL" python -m restaurant.seed staff --username sam --role foh'
```

Supported roles are `foh`, `kitchen`, `cashier` and `manager`. The migration job uses owner credentials. The serving API uses the limited `restaurant_api` role.

## Run the checks

```powershell
.venv/Scripts/python.exe scripts/local.py test
.venv/Scripts/python.exe scripts/e2e.py
npm.cmd run build
```

The first two commands create separately named temporary databases and apply the migrations from empty. The browser suite launches isolated services on ports 3051 and 8051, uses separate Chrome sessions for each actor, and exercises a 390 × 844 guest viewport. Install Chrome, or set `E2E_BROWSER_CHANNEL` to an installed Playwright Chromium channel. Playwright traces and credential screenshots are disabled.

Set `PG_CLIENT_DIR` to a directory containing matching `pg_dump` and `pg_restore` tools to include the restore rehearsal in the browser run. The rehearsal restores into a new database and compares every application table and sequence against the source, including immutable receipt snapshots. Its private archive is `.local/acceptance.dump`.

After changing API models, export the OpenAPI document and regenerate the frontend contract.

```powershell
.venv/Scripts/python.exe scripts/local.py openapi
npm.cmd run api:types
```

## Production configuration

Use the Next.js web service, a long-running FastAPI service and a private `restaurant` schema on Supabase PostgreSQL. Supply secrets through the deployment secret store.

| Variable | Consumer and purpose |
|---|---|
| `MIGRATION_DATABASE_URL` | Migration job. SQLAlchemy `postgresql+psycopg` URL for the schema owner. |
| `DATABASE_URL` | API. SQLAlchemy URL for `restaurant_api`. Set `sslmode=verify-full` and the appropriate trusted root certificate for hosted PostgreSQL. |
| `SESSION_SECRET` | API and migration job. Persist a random secret of at least 32 characters. Used for token digests, signed quotes and encrypted replay results and QR locators. Back it up separately from the database. |
| `PUBLIC_BASE_URL` | Guest-facing browser origin. Use HTTPS in production. The API uses this address for printed table QR links and write-origin checks. |
| `APP_ENV` | Set to `production` for secure cookies. Demo seeding requires `development`. |
| `API_ORIGIN` | Set the internal FastAPI service origin at Next.js build time and runtime. |
| `INITIAL_STAFF_USER`, `INITIAL_STAFF_PASSWORD` | Bootstrap manager credentials for an empty installation. |
| `QUOTE_TTL_SECONDS` | Quote lifetime, default 600 seconds. |

Provision the limited login role before running `python -m restaurant.setup` in the API image. The job applies Alembic migrations, grants runtime privileges and creates the initial manager. Deploy the API with `uvicorn restaurant.main:app --host 0.0.0.0 --port 8000 --no-access-log`. Configure the same-origin reverse proxy to allow long-lived SSE connections, disable response buffering on `/api/staff/events`, and omit private URLs and request bodies from access logs.

Use a direct PostgreSQL connection or Supavisor session mode. Disable the Supabase Data API. Enable managed backups and rehearse restoration into a separate project. Monitor readiness, failed submissions, settlement conflicts, oldest queued ticket age and the time since the last successful dashboard snapshot. Links to the hosting guides are in [the database specification](docs/POSTGRESQL.md).

Before opening service, set `PUBLIC_BASE_URL` to the web address guests can open on their phones, then restart the API. Sign in as a manager and go to **Staff → Tables**. On each table card select **View & print → Print QR code** and put the labeled sign on the matching table.

Seat the party in **Tables** and give them the visit code. Scanning the sign opens that table’s menu. Guests enter the current visit code to order. **Staff → Orders** shows the order number and table name together. Further rounds for the same visit appear on that order. Check a scan on the guest network and confirm pricing, availability, taxes and a receipt on the restaurant’s printer with the operating staff.

See [the implementation handoff](docs/HANDOFF.md) for the workflow checks and launch dependencies. The original specifications are retained in the repository root.
