# Deploying the STETS demo on Railway

This guide deploys a **temporary public demo** of STETS on Railway so that the client group and
the teacher can test the system online with demo data.

- One Railway project = **one MySQL database** + **one app service**.
- The app service serves the API **and** the built React app on the **same URL**, so the session
  cookie stays same-origin (`Secure`, `SameSite=Strict`).
- The demo is meant to be **switched off after 18.12.2026** (see step 8).

The Docker image is built from the `Dockerfile` in the repository root: a Node 24 stage builds
`frontend/dist`, and a Python 3.14 stage runs the API and serves the built app from `/app/static`.

---

## 1. Create the Railway account

1. Go to <https://railway.com> and sign up with GitHub (the trial plan does not need a card).
2. Install the Railway app on your GitHub account so Railway can read the repositories:
   <https://github.com/apps/railway-app/installations/new>.

## 2. Create the project and the database

1. Click **New Project** -> **Deploy MySQL** (one click, from the template marketplace).
2. Railway creates a project with a single **MySQL** service. Wait until it is **healthy**
   (the deploy log ends with a MySQL version banner).

Keep the name of the MySQL service in mind; the default is `MySQL`. The examples below use
`MySQL`; if your service has another name, replace it.

## 3. Add the application service

1. In the project canvas click **+ New** -> **GitHub Repo** -> select **SoDiablo/Stets**.
2. Railway finds the `Dockerfile` in the repository root and builds it automatically.
3. The service is deployed from the repository's **main** branch by default.

Railway injects a `PORT` variable; the start script listens on it. The scheduler runs inside that
single process, so the service must keep running **one** worker (the default).

## 4. Set the variables of the app service

Open the app service -> **Variables**. Add the variables below. Use the **RAW Editor** to paste
them all at once.

The MySQL service exposes these variables (per the Railway MySQL documentation):
`MYSQLHOST`, `MYSQLPORT`, `MYSQLUSER`, `MYSQLPASSWORD`, `MYSQLDATABASE`, `MYSQL_URL`.

Reference another service's variable with `${{SERVICE_NAME.VARIABLE_NAME}}`.

| Variable                   | Value                                              |
| -------------------------- | -------------------------------------------------- |
| `APP_ENV`                  | `development`                                      |
| `APP_SERVE_FRONTEND`       | `true`                                             |
| `APP_FRONTEND_DIST`        | `/app/static`                                      |
| `APP_TIMEZONE`             | `Europe/Istanbul`                                  |
| `APP_CORS_ORIGINS`         | `https://<app-domain>` (step 6)                    |
| `FRONTEND_BASE_URL`        | `https://<app-domain>` (step 6)                    |
| `DB_HOST`                  | `${{MySQL.MYSQLHOST}}`                             |
| `DB_PORT`                  | `${{MySQL.MYSQLPORT}}`                             |
| `DB_NAME`                  | `${{MySQL.MYSQLDATABASE}}`                         |
| `DB_USER`                  | `${{MySQL.MYSQLUSER}}`                             |
| `DB_PASSWORD`              | `${{MySQL.MYSQLPASSWORD}}`                         |
| `DB_TEST_NAME`             | `stets_test`                                       |
| `JWT_SECRET`               | a new random value (see below)                     |
| `JWT_EXPIRE_MINUTES`       | `30`                                               |
| `AUTH_MAX_FAILED_ATTEMPTS` | `3`                                                |
| `AUTH_LOCK_MINUTES`        | `15`                                               |
| `APP_DEMO_PASSWORD`        | a **new** password, used only for this online demo |
| `SMTP_HOST`                | `localhost`                                        |
| `SMTP_PORT`                | `1025`                                             |
| `SMTP_USER`                | (empty)                                            |
| `SMTP_PASSWORD`            | (empty)                                            |
| `SMTP_FROM`                | `no-reply@stets.local`                             |

**About `DB_USER`.** Railway's MySQL service creates a user named `root` and exposes it as
`MYSQLUSER`, so `DB_USER=${{MySQL.MYSQLUSER}}` normally becomes `root`. The application has no
requirement for a separate user: it only needs a user that may read and write the `stets`
database. Using `root` over Railway's **private network** is acceptable for this short-lived
demo. If you prefer a dedicated user, create one in the MySQL service (Variables -> a MySQL
variable, or through the MySQL shell) and point `DB_USER`/`DB_PASSWORD` at it instead.

**Generate the `JWT_SECRET` locally** (it is never printed into a file or a commit):

```bash
python -c "import secrets;print(secrets.token_urlsafe(48))"
```

Paste the result into the `JWT_SECRET` variable and **seal** it (the three-dot menu next to the
variable -> _Seal_). Do the same for `DB_PASSWORD` and `APP_DEMO_PASSWORD`.

> `APP_ENV` must stay `development`: `python -m app.seed` and `python -m app.demo` refuse to run
> when `APP_ENV=production`, and the demo needs both.

## 5. Deploy

Click **Deploy** (or push a commit to the connected branch). The deploy log shows:

```text
[stets] applying database migrations...
[stets] creating demo users and categories...
[stets] loading demo data...
[stets] starting the API on port 8000...
```

The image waits for the MySQL service to be reachable before the migrations run. If the
migrations fail because MySQL is not ready yet, redeploy the service.

## 6. Generate the public domain

1. Open the app service -> **Settings** -> **Networking**.
2. Click **Generate Domain**. Railway creates a domain such as
   `stets-demo-production-xxxx.up.railway.app`.
3. Put that domain into the two variables below and redeploy:

| Variable            | Value                                               |
| ------------------- | --------------------------------------------------- |
| `APP_CORS_ORIGINS`  | `https://stets-demo-production-xxxx.up.railway.app` |
| `FRONTEND_BASE_URL` | `https://stets-demo-production-xxxx.up.railway.app` |

The same domain works for both: the app and the API are on the same origin.

## 7. Check the demo

1. Open the domain in a browser. The login page of the app appears.
2. Log in with one of the three demo accounts. The password is the value of `APP_DEMO_PASSWORD`:

   | Role            | E-mail                 |
   | --------------- | ---------------------- |
   | Yönetici        | `yonetici@stets.local` |
   | Depo Sorumlusu  | `depo@stets.local`     |
   | Teknik Personel | `teknik@stets.local`   |

3. The dashboard shows the demo figures:

   | Indicator      | Value          |
   | -------------- | -------------- |
   | Toplam Ürün    | 8              |
   | Düşük Stok     | 2              |
   | Aktif Zimmet   | 3              |
   | Gecikmiş İade  | 1              |
   | Açık Arıza     | 2              |
   | Yaklaşan Bakım | 2 (1 gecikmiş) |

4. The API documentation is at `https://<app-domain>/api/docs`.

## 8. Reset the demo data online

The demo data is only created when the database is empty, so the simplest and safest way to get
a clean demo is to **replace the database**:

1. Open the **MySQL** service -> **Settings** -> the danger area -> **Delete** the service (or
   remove the service from the project).
2. Add a new **MySQL** service to the same project.
3. The variables of the app service still reference `MySQL.MYSQLHOST` and the other variables by
   name, so they keep working when the service name stays `MySQL`. If the new service has a
   different name, update the reference variables.
4. **Redeploy** the app service. The migrations run again, the demo users and the demo data are
   created from scratch, and the dashboard shows the same figures as in step 7.

The start script also survives a plain restart: `python -m app.demo` exits with 0 when the demo
data is already there and adds nothing, so restarting the app never duplicates data.

## 9. Switch the demo off after 18.12.2026

1. Open the **app service** -> **Settings** -> **Networking** -> remove the generated domain, or
   delete the app service.
2. Delete the **MySQL** service as well (it holds the demo data).
3. Delete the Railway project if nothing else is in it.

No change to the repository is needed: the Dockerfile, `railway.json` and the two new settings
are inactive in normal local development (`APP_SERVE_FRONTEND` defaults to `false`).

---

## Troubleshooting

| Problem                                                               | Cause                                                                                                 | Fix                                                         |
| --------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| The deploy log stops at the migrations                                | MySQL was not reachable yet                                                                           | Redeploy the service; the private network needs a moment    |
| `Seed refused: demo data must not be created when APP_ENV=production` | `APP_ENV=production`                                                                                  | Set `APP_ENV=development` and redeploy                      |
| `Seed refused: set APP_DEMO_PASSWORD in .env`                         | `APP_DEMO_PASSWORD` missing                                                                           | Add it (at least 8 characters) and redeploy                 |
| The login page loads but the login fails                              | The browser is on HTTPS and the cookie is `Secure`, but the domain is missing from `APP_CORS_ORIGINS` | Set `APP_CORS_ORIGINS` to the exact domain and redeploy     |
| The API answers but the page is blank                                 | `APP_SERVE_FRONTEND` is not `true`                                                                    | Set it to `true` and redeploy                               |
| The deploy fails with "port already in use"                           | A start command was set in the dashboard                                                              | Remove the custom start command; the image has its own      |
| The health check fails                                                | The service does not listen on `PORT`                                                                 | The start script uses `${PORT:-8000}`; check the deploy log |
