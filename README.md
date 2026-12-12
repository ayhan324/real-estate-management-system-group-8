# EstateDesk · Real Estate Property Management System
## Team Members — Group 8

- Ali Ayhan Ceberut (@ayhan324)
- [Zeynep Yelboğa] (@yelbogazy)
- [Esra Halepli] (@atilimunistudent)
## Live Demo

[Open EstateDesk](https://www.estatadesk8.store/)

The live application runs on Vercel and uses Supabase PostgreSQL.
EstateDesk is an internal property management application for the CMPE341 Database Design and Management course. It tracks owners, properties, tenants, leases, rent payment records, and maintenance requests. The dashboard reads live PostgreSQL aggregates. The interface is in English and all financial values are in Turkish Lira (TRY).

The stack is Python 3.12, Flask, Flask-Login, Flask-WTF CSRF protection, Werkzeug scrypt password hashing, psycopg 3, PostgreSQL 17, Jinja2, HTML5, Bootstrap 5, CSS, and a small JavaScript file. Docker Compose runs PostgreSQL and the Gunicorn web server in separate containers.

## Run on Windows with Docker Desktop

1. Install and open [Docker Desktop](https://www.docker.com/products/docker-desktop/). Use Linux containers with the WSL 2 backend and wait for Docker Desktop to show that the engine is running.
2. Open PowerShell in the project folder containing `docker-compose.yml`. If you downloaded a ZIP, extract it first.
3. Start the stack.

   ```powershell
   docker compose up --build
   ```

4. Open [http://localhost:8080](http://localhost:8080) and sign in using a development account from the table below.

On the first run, Docker downloads the base images and installs Python packages. PostgreSQL creates the schema and seeds the examples on an empty volume. The web container waits for the database health check. Port 8080 is bound to localhost. The PostgreSQL service does not publish a host port.

If port 8080 is occupied, set `$env:WEB_PORT = "8088"` in PowerShell, run Compose again, and open `http://localhost:8088`. Bash users can run `WEB_PORT=8088 docker compose up -d`.

### Fictional development accounts

| Username | Password | Role |
| --- | --- | --- |
| `admin` | `AdminDemo!341` | Administrator. Reads and changes business records. |
| `viewer1` | `ViewerOne!341` | Standard user. Reads, searches, and filters records. |
| `viewer2` | `ViewerTwo!341` | Standard user. Reads, searches, and filters records. |

These accounts and the default Compose credentials are for private development. The database stores password hashes. For future deployment, use environment-specific credentials and a random `SECRET_KEY`, disable demo seeding on a fresh volume with `SEED_DEMO_DATA=false`, provision separate application users, and enable `SESSION_COOKIE_SECURE=true` when serving behind HTTPS. `.env.example` documents the optional Compose settings. Local `.env` files are ignored by Git.

### Stop, resume, or inspect the stack

```powershell
docker compose ps
docker compose logs web db
docker compose stop
docker compose start
```

`docker compose up -d --wait` starts the stack in the background and waits for the database and sign-in page to become ready. `docker compose down` removes its containers and network while preserving the PostgreSQL volume. The seed script only runs when PostgreSQL initializes an empty volume, so restarting preserves edits and avoids duplicate examples. `docker compose down -v` permanently deletes this project's database and is useful only when deliberately resetting disposable development data.

### Run directly with Python and PostgreSQL

Docker is the simplest local option. For direct development, install Python 3.12 and PostgreSQL 17 with the `btree_gist` extension available. Connect to PostgreSQL as a database administrator with `psql -U postgres`, then run these commands. The password prompt keeps the password out of the SQL command.

```sql
CREATE ROLE estate_desk LOGIN;
\password estate_desk
CREATE DATABASE estate_desk OWNER estate_desk;
\q
```

From the project directory, run the following commands in Bash. Replace `YOUR_LOCAL_PASSWORD` with the local role password, URL-encoded if it contains reserved characters.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export DATABASE_URL='postgresql://estate_desk:YOUR_LOCAL_PASSWORD@127.0.0.1:5432/estate_desk'
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
PGTZ=Europe/Istanbul psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -1 \
  -f database/schema.sql -f database/sample_data.sql
python -m flask --app 'app:create_app' run --port 8080
```

Apply the SQL files once to a fresh database. In PowerShell, create the virtual environment with `py -3.12 -m venv .venv` and activate it with `.\.venv\Scripts\Activate.ps1`. Assign variables with `$env:DATABASE_URL = "…"` and `$env:SECRET_KEY = (python -c "import secrets; print(secrets.token_hex(32))")`. Set `$env:PGTZ = "Europe/Istanbul"` before running `psql $env:DATABASE_URL -v ON_ERROR_STOP=1 -1 -f database/schema.sql -f database/sample_data.sql`. Alternatively, supply the individual `DB_HOST`, `DB_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` variables instead of `DATABASE_URL`.

## Database design

| Base table | Primary key | Purpose |
| --- | --- | --- |
| `owners` | `owner_id` | Owner names, contact details, and property ownership. |
| `properties` | `property_id` | Address, type, area, asking rent, and owner. |
| `tenants` | `tenant_id` | Tenant names and contact details. |
| `leases` | `lease_id` | Property, tenant, contract dates, monthly rent, and deposit. |
| `payments` | `payment_id` | Rent amounts due and received for a lease. |
| `maintenance` | `maintenance_id` | Property requests, dates, cost, priority, and work status. |
| `app_users` | `user_id` | Independent login accounts and roles. |

```mermaid
erDiagram
    OWNERS ||--o{ PROPERTIES : owns
    PROPERTIES ||--o{ LEASES : has
    TENANTS ||--o{ LEASES : signs
    LEASES ||--o{ PAYMENTS : records
    PROPERTIES ||--o{ MAINTENANCE : requires
    APP_USERS {
        int user_id PK
        string username UK
        string email UK
        text password_hash
        string role
    }
```

Each child has a required foreign key. Each parent can have zero or more children. Deleting an owner, property, tenant, or lease with dependents fails with an explanatory message. The application validates form inputs, sends parameterized SQL through psycopg, and rolls back writes that violate database rules.

- **Lease dates** use `[start_date, end_date)`. An end date can be shared with the next lease’s start date. A GiST exclusion constraint over the property ID and date range prevents overlapping leases, including concurrent inserts. `lease_overview` calculates Upcoming, Active, and Expired.
- **Property status** comes from `property_overview`. An active lease takes precedence over an in-progress maintenance request. The remaining properties are Available.
- **Payment status** comes from `payment_overview`. A payment date makes the record Paid. An unpaid record is Overdue only after its due date. A write-time trigger rejects future payment dates, and a CHECK constraint requires a method for paid records.
- **Maintenance** stores work status because an administrator changes it as work progresses. A completion date is required exactly when the status is Completed and cannot precede the request date.
- **Dashboard income** sums monthly rent from active leases. Asking rents and actual payments are tracked separately. Application database sessions use the Europe/Istanbul time zone for calendar rules.

The seed includes fictional properties in Ankara, Istanbul, and Izmir. Contacts use clearly labeled demo names, non-dialable phone values, and addresses on the reserved `.invalid` email domain. Payment records use invented amounts and generic payment methods. Each of the eight properties has a separately generated architectural image bundled with the project. Keep any records you add to the demo fictional and use images you have permission to use.

The dates are relative to the first initialization date. As time passes, the SQL views recalculate statuses from the stored dates.

### Refresh an existing demo database

If you initialized the database before the separate property images were added, update the project files in the same folder and run these commands from there. Keep your existing PostgreSQL volume.

```powershell
docker compose up -d --build --wait
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -f /project-db/refresh_demo_data.sql'
```

The refresh recognizes the original demo contacts and property addresses. It keeps record IDs, lease and payment history, and photos already set by an administrator. It can be run again safely. The script leaves manually entered contact details and addresses in place. Review those separately before sharing your demo. Fresh installs already include the refreshed sample data.

### Execute the course queries

With the Compose stack running, use the following command in PowerShell or Bash. The single quotes let the container shell expand its own PostgreSQL settings.

```sh
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -f /project-db/queries.sql'
```

If PostgreSQL is installed locally, use `psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/queries.sql` in Bash. The file demonstrates a three-table join for active leases, a left join with grouping and ordering that includes owners with no properties, and a subquery for above-average asking rents.

## Test the application

```powershell
docker compose exec -T web python -m unittest discover -s tests -v
```

The tests exercise the real schema and Flask routes, including authentication, both roles, CRUD, search, CSRF, database constraints, date boundaries, concurrent lease exclusion, and the example SQL. Each test creates and removes its own temporary PostgreSQL database without changing the application's records. For a native run, use the same database settings and run `python -m unittest discover -s tests -v`. The test connection needs permission to create databases and install the trusted `btree_gist` extension in them.

## Project structure and presentation guide

| Path | What to edit or explain |
| --- | --- |
| `app.py` | Application factory, session login and logout, route permissions, dashboard SQL, and record transactions. |
| `config.py`, `db.py` | Environment settings and one PostgreSQL connection per request. |
| `records.py` | Fields, choice lists, dropdown queries, search configuration, and server-side validation for each module. |
| `database/schema.sql` | Seven base tables, foreign keys, checks, indexes, payment date trigger, and read views. |
| `database/sample_data.sql`, `database/queries.sql` | Demo dataset and three course queries. |
| `database/Dockerfile`, `database/initialize.sh` | PostgreSQL image and first-run schema/seed initialization. |
| `templates/` | `base.html` holds navigation. Six module templates extend `list.html`. `form.html` renders fields from `records.py`. Login, dashboard, and detail views have their own templates. |
| `static/css/style.css`, `static/js/main.js` | Layout and colors, delete confirmations, and unavailable image fallbacks. |
| `static/images/`, `static/vendor/` | Generated architectural imagery, locally bundled Bootstrap, and Bootstrap Icons with their licenses. |
| `tests/test_system.py` | PostgreSQL and Flask integration coverage. |
| `Dockerfile`, `docker-compose.yml` | Gunicorn image, services, health check, local port, and persistent volume. |

To change a list layout, edit the module template. To change its input fields, update `records.py` and any corresponding SQL. To change a stored rule, update the schema and its tests. On an existing database, apply an explicit migration for the schema change. Updating the initialization SQL alone only affects fresh volumes.
