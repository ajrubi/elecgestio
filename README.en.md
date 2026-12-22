# ElecGestió — Rubí City Council

**Language:** [Català](README.md) · [Castellano](README.es.md) · English

Web application to manage a municipality's **elections** and follow their
**turnout** and **vote count** on election day: setting up elections, parties
and polling stations, entering each station's turnout checkpoints and votes,
calculating results and council seats (D'Hondt), consulting results and
publishing them as open data. It replaces an old Access/Oracle application.

It has three parts: a **public area** (turnout, votes and summary by station),
a **management area** for the people entering data on election day and an
**administration area** (elections, party catalogue, recycle bin, historical
data migration and audit).

In Rubí, the results it produces are published as open data
([`ajrubi/opendata`](https://github.com/ajrubi/opendata)) and shown on the
public portal <https://eleccions.rubi.cat/> (code at
[`ajrubi/eleccions`](https://github.com/ajrubi/eleccions)).

## Screenshots

**Public area**

| | |
|---|---|
| ![Turnout](captures/participacio.png)<br>**Turnout.** Turnout checkpoints by time, district and station, compared with a previous election. | ![Votes by party](captures/vots.png)<br>**Votes by party.** Count indicators (roll, turnout, valid, blank, invalid) and each party's votes and %. |
| ![Summary by station](captures/meses.png)<br>**Summary by station and party.** Status of each station and each party's votes, with filters and CSV/PDF download. | ![Sign in](captures/entrar.png)<br>**Access to management.** Sign-in with the corporate directory user; the profile decides what can be done. |

**Management and administration** (sign-in required)

| | |
|---|---|
| ![Management](captures/gestio.png)<br>**Management.** Entry to the turnout and count modules of the current election, according to the profile. | ![Turnout: opening and checkpoints](captures/gestio-participacio.png)<br>**Turnout: opening and checkpoints.** Opening and checkpoints of each station, with percentages, polling place and filters by district and section. |
| ![Station count](captures/gestio-escrutini.png)<br>**Station count.** Tally sheet data and each party's votes, checking that the count matches the total number of voters. | ![Administration](captures/administracio.png)<br>**Administration.** Elections, recycle bin, parties, equivalent parties, data migration and audit. |
| ![Elections](captures/administracio-convocatories.png)<br>**Elections.** List with search, filters and the status of each module; wizard to create a new one. | ![Data migration](captures/administracio-migracio.png)<br>**Data migration.** Step-by-step load of historical data from CSV, with validation, reconciliation and undo of the last step. |

## Features

- **Turnout** (independent module): opening of the stations and 2 or 3 turnout
  checkpoints per station, with the time of each checkpoint.
- **Count** (independent module): votes for each party, blank, invalid and
  total per station, counted status and reporting time. Temporary station lock
  so two people do not edit it at the same time.
- Each module has its own status: `PREPARACIO`, `PROVES`, `OBERTA`
  (provisional) or `TANCADA` (final). Test data is never published.
- **Station rules** checked in the API and in the database:
  checkpoint 1 ≤ checkpoint 2 ≤ checkpoint 3 ≤ roll and total votes ≤ roll.
- **Results**: each party's % over valid votes (LOREG, Spanish electoral law)
  and council seat allocation with the D'Hondt method in local elections.
- **Comparisons** with a previous election of the same type, with party
  equivalences between elections.
- **Administration**: elections, party catalogue, roll and polling places per
  election, recycle bin, historical data migration (CSV) and access and query
  audit.
- **Open data**: read-only `od_*` views for the ETL that produces the public
  CSVs.

## Architecture

```
api/   FastAPI + SQLAlchemy 2 + Alembic (Python 3.14, uv)
  src/elecgestio_api/
    domain/      pure rules and calculations (turnout, count, D'Hondt, indicators)
    services/    use cases over the database
    routers/     REST API: /api/v1/public, /api/v1/auth, management and administration
    auth/        sign-in, roles, session (JWT in an HttpOnly cookie), attempt limit
  migrations/    database schema (Alembic)
  tests/         unit and integration tests (synthetic data)
web/   Vue 3 + Vite + TypeScript, served by nginx (proxies to the API)
```

- Only the API accesses the database.
- JSON logs on standard output.
- `/healthz` (liveness) and `/readyz` (with database) as health probes.

## Data connection

| Resource | Purpose | Configuration |
|---|---|---|
| **MySQL 8.4** (application database) | Elections, stations, votes, audit and open data views | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSL_CA`, `DB_SSL_VERIFY_HOSTNAME` |
| **Sign-in API** (HTTP, against the LDAP / Active Directory directory) | Check user and password | `LOGIN_API_URL`, `LOGIN_API_ENTORN`, `LOGIN_API_TIMEOUT` |
| **Roles database** (same MySQL server, read-only) | Each user's profile in the application | `ADMIN_APPS_DB`, `ADMIN_APPS_CODIGO_APP`, `ROL_ADMIN`, `ROL_GESTIO` |

**Sign-in.** The API sends `POST {LOGIN_API_URL}` with
`{"usuario": "<user>", "password": "<Base64 UTF-8>", "entorno": "<LOGIN_API_ENTORN>"}`.
Only a 2xx answer whose `auth.status` is the boolean `true` lets the user in,
and only `auth.nombre` is used. The password is never stored or written to the
logs. Use an `https://` URL.

**Roles.** The profile is read from the `aplicacion`, `rol` and `rol_usuario`
tables of the `ADMIN_APPS_DB` database, for the application code
`ADMIN_APPS_CODIGO_APP`. Recognised roles: `ROL_ADMIN` (administration) and
`ROL_GESTIO` (management). The role is read again at every session renewal.

**Database users** (least privilege): one user with DDL rights to run the
migrations and another, without DDL, for the running API (plus `SELECT` on the
roles database). A third, optional user with `SELECT` only on the `od_*` views,
for the open data ETL.

## Data structure

Main tables (see `api/migrations/`):

| Table | Contents |
|---|---|
| `tipo_convocatoria`, `convocatoria` | Election types and elections, with each module's status and the number of checkpoints |
| `opcion`, `convocatoria_opcion` | Party catalogue and each election's parties (order on the report, colour) |
| `colegio`, `seccion_colegio`, `censo_mesa`, `mesa` | Polling places, stations and roll per election; checkpoints, blank, invalid, total and status of each station |
| `voto_mesa` | Each party's votes at each station |
| `resultado_historico` | Results of migrated past elections |
| `auditoria` | Log of accesses and write operations |

**Open data views** (contract with the ETL; only elections with a module in
`OBERTA` or `TANCADA` are shown):

| View | One row per |
|---|---|
| `od_convocatorias` | election, with each module's status |
| `od_mesas` | election × station: roll, opening, checkpoints, blank, invalid, total, counted |
| `od_votos` | election × station × party |
| `od_totales` | election: municipal totals and turnout and count % |
| `od_resultados` | election × party: votes, % over valid votes and seats |

**Calculation rules** (the same in the API, in the views and on the public
portal):

- **Total votes** = parties + blank + invalid of the counted stations.
- **Turnout** = total votes / roll of the counted stations.
- **Valid votes** = parties + blank: base of each party's % (LOREG).
- **Checkpoint %** = checkpoint voters / roll of the stations that reported it.
  With 2 checkpoints, `AVAN3` repeats the value of `AVAN2`.
- **% counted** = counted stations / total stations.

## Prerequisites

| For… | You need |
|---|---|
| Developing the API | Python 3.14 and [uv](https://docs.astral.sh/uv/) |
| Developing the web | Node 22 and npm |
| Running it | A **MySQL 8.4** server and, to sign in to management, the sign-in API and the roles database |
| Containers | Docker or any OCI-compatible container engine |

The public area works without the sign-in API.

## Installation and start-up

With a **local** MySQL and synthetic data (never against a production
database):

```bash
# API
cd api
uv sync
uv run pytest -q                                             # unit tests
ELECGESTIO_TEST_ADMIN_URL='mysql+pymysql://root:<pwd>@127.0.0.1:3306/' uv run pytest -q   # + integration
DB_USER=<user> DB_PASSWORD=<pwd> DB_NAME=elecgestio uv run alembic upgrade head
JWT_SECRET=<32+ random characters> uv run uvicorn elecgestio_api.main:app --reload

# Web (proxy /api → localhost:8000)
cd web
npm ci
npm run dev
npm test
```

Credentials go in a local `.env`, outside the repository. Integration tests
only run against a local or CI database (`ELECGESTIO_TEST_ALLOWED_HOSTS`).

### Environment variables

| Variable | Default | Description |
|---|---|---|
| `APP_ENV` | `dev` | `dev`, `test` or `prod` |
| `APP_VERSION` | `0.0.0-dev` | Version shown in the logs |
| `LOG_LEVEL` | `info` | `debug`, `info`, `warn` or `error` |
| `APP_TIMEZONE` | `Europe/Madrid` | Local time of the election |
| `DB_HOST`, `DB_PORT`, `DB_NAME` | `localhost`, `3306`, `elecgestio` | Database |
| `DB_USER`, `DB_PASSWORD` | `elecgestio_api`, (empty) | API user (no DDL) |
| `DB_SSL_CA` | (empty) | Certificate authority: when set, TLS is required |
| `DB_SSL_VERIFY_HOSTNAME` | `true` | `false` if the server certificate does not carry its name |
| `DB_CONNECT_TIMEOUT` | `5` | Seconds |
| `LOGIN_API_URL` | (empty) | Sign-in API; empty = no access to management |
| `LOGIN_API_ENTORN` | `P` | `entorno` field of the request |
| `LOGIN_API_TIMEOUT` | `8` | Seconds |
| `ADMIN_APPS_DB` | `roles` | Roles database |
| `ADMIN_APPS_CODIGO_APP` | `elecgestio` | Application code in the roles database |
| `ROL_ADMIN`, `ROL_GESTIO` | `admin`, `editor` | Role codes |
| `JWT_SECRET` | (empty) | **Required.** Session signing key (at least 32 random characters) |
| `SESSION_MINUTES`, `SESSION_MAX_HOURS` | `30`, `8` | Session renewal and maximum length |
| `LOGIN_MAX_FAILURES`, `LOGIN_WINDOW_SECONDS` | `5`, `300` | Failed attempt limit per IP and per user |
| `TRUSTED_PROXY_HOPS` | `2` | Proxies in front of the API that append to `X-Forwarded-For` |
| `PUBLIC_CACHE_SECONDS` | `10` | Public area cache |
| `PUBLIC_MAX_REQUESTS_MINUTE` | `240` | Requests per IP and minute in the public area |
| `CONSULTES_FINESTRA_MIN` | `5` | Window to group repeated queries in the audit |

## Container deployment

Two images, non-root and with no state on disk:

```bash
git clone https://github.com/ajrubi/elecgestio.git
cd elecgestio
docker build -t elecgestio-api:X.Y.Z api
docker build -t elecgestio-web:X.Y.Z web
```

1. **Database:** create the database and the users (DDL and API) and apply the
   schema with the DDL user:
   ```bash
   docker run --rm -e DB_HOST=... -e DB_USER=<ddl> -e DB_PASSWORD=... \
     elecgestio-api:X.Y.Z alembic upgrade head
   ```
   Then grant the API user the minimum rights on the tables.
2. **API** (port 8000, a single process: the attempt limit and the public cache
   live in memory):
   ```bash
   docker network create elecgestio
   docker run -d --name api --network elecgestio --env-file .env elecgestio-api:X.Y.Z
   ```
3. **Web** (nginx, port 8080). It proxies `/api/` to the **`api:8000`**
   container, which must be on the same network under that name:
   ```bash
   docker run -d --name web --network elecgestio -p 8080:8080 elecgestio-web:X.Y.Z
   ```
4. **Check:** `curl http://localhost:8080/healthz` and
   `curl http://localhost:8080/api/healthz`.

In production: a reverse proxy with TLS in front of the web,
`TRUSTED_PROXY_HOPS` matching the proxies in place and `/readyz` as the
readiness probe. To upgrade, apply the new migrations first and then replace
the containers.

## Licence

Copyright © 2026 Ajuntament de Rubí. This project is **free software**
released under the **European Union Public Licence (EUPL) v. 1.2**: see
[`LICENSE`](LICENSE) and the ownership notice [`NOTICE`](NOTICE). The EUPL
is the licence the European Commission created so that public
administrations can share their software, and it has official versions in
every EU language, all with the same legal value.

In short:

- **You may** use, study, copy, modify and redistribute it, for example
  other councils and public administrations.
- **It will always be free.** Whoever distributes this software or a
  modified version, or offers it as an online service, must do so under the
  same EUPL and with the source code. Nobody can make a closed or
  proprietary version.
- **Authorship must be credited** to Ajuntament de Rubí: the copyright, the
  `NOTICE` and the licence must be kept, and modified versions must state
  that they have been modified and when.
- **The Council's name and coat of arms** are not licensed: a modified
  version cannot be presented as an official one.
- **Tell us about your changes.** We ask you to let us know by opening an
  *issue* or a *pull request* in this repository, so we can share the
  improvements with every council. This is a request to collaborate, not a
  condition of the licence.

The software is provided without any warranty (Articles 7 and 8 of the
EUPL).
