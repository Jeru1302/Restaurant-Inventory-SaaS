# Restaurant Inventory Management System

This is a beginner-friendly Flask and SQLite application for the college practical project.

## Run locally

1. Create and activate a Python virtual environment.
2. Install dependencies with `pip install -r requirements.txt`.
3. In PowerShell, set a temporary session key and start the app:

   ```powershell
   $env:SECRET_KEY = (python -c "import secrets; print(secrets.token_hex(32))")
   python app.py
   ```
4. Sign in using one of the demo accounts below. The database is created in `instance/inventory.db` the first time the app starts.

| Organisation | Plan | Username | Password |
| --- | --- | --- | --- |
| Flavours Restaurant | Starter Plan, 25 ingredients | `restaurant` | `restaurant123` |
| Flavours Cafe | Growth Plan, 25 ingredients | `cafe` | `cafe123` |

The demo accounts are for local coursework only. The app requires a `SECRET_KEY` of at least 32 characters and will stop with an error if it is missing or too short.

When the app starts, it updates the two existing demo organisation rows in place. Their organisation IDs and all related records are preserved. The dashboard charts load Chart.js from a CDN, so an internet connection is needed to display the charts.

## Web pages

- `/login` signs into the Flavours Restaurant or Flavours Cafe workspace.
- `/dashboard` shows the signed-in organisation, plan, inventory count, and plan allowance.
- `/ingredients` lists ingredients and provides forms to add, edit, and delete them.
- `/purchases` records deliveries and displays that organisation's purchase history.
- `/waste` records discarded ingredients and displays that organisation's waste history.
- `/expiry` shows expired, near-expiry, and later-expiry purchase batches. The dashboard also shows an expiry summary.
- `/reports` shows inventory, purchase, waste, and expiry reports. The waste report can be filtered by date range.

## Starter API

- `POST /login` with `username` and `password`
- `POST /logout`
- `GET /api/organisation` for the signed-in organisation's plan
- `GET /api/ingredients` to list that organisation's ingredients
- `POST /api/ingredients` with `name` and `unit` to add one within its plan limit

The login session determines the organisation. Ingredient, purchase, and waste routes use the signed-in organisation. Purchase and waste records are linked to an ingredient and organisation in SQLite. Waste quantities are limited by that organisation's recorded purchases less previous waste entries.

## Docker deployment (Ubuntu 22.04)

Run these commands in an Ubuntu terminal, from the project folder shared with the Ubuntu VM. Do not run them from Windows PowerShell.

1. Stop any locally running Flask app so the SQLite file is not being changed during the initial copy.
2. Check that the existing database is present:

   ```bash
   ls -l instance/inventory.db
   ```

3. Build and start the application with Docker Compose 1.29.2:

   ```bash
   docker-compose up -d --build
   ```

4. Check the service and, if needed, view its startup log:

   ```bash
   docker-compose ps
   docker-compose logs -f web
   ```

5. Open `http://localhost:5000/login` in a browser running in Ubuntu. If opening the app from Windows, use the Ubuntu VM's reachable IP address with port `5000`; access depends on the VirtualBox network mode.

The `web` service exposes port `5000`. The Docker image includes the Flask application, schema, templates, static files, and requirements. `docker-compose.yml` uses Compose file version 3.8, which is supported by Docker Compose 1.29.2.

### Database persistence and existing data

The application database is stored in the named Docker volume `restaurant_inventory_data`, mounted at `/app/instance`. On the first start only, if the volume does not already contain `inventory.db`, `docker-entrypoint.sh` copies the existing `instance/inventory.db` from the project folder. That source folder is mounted read-only, so the original database file is not overwritten or deleted. The container uses the copy in the named volume after that; later starts reuse it.

Use `docker-compose down` to stop the service. The named database volume remains in place. Do not use `docker-compose down -v` if you want to keep the Docker database.

To configure a secure key, create a local `.env` file in the project directory and set `SECRET_KEY` to a random value at least 32 characters long. You can generate one in Ubuntu with:

```bash
python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"
```

Copy the generated `SECRET_KEY=...` line into `.env`. Compose reads it automatically, and its required-variable check refuses to continue if the key is missing. `.env` is excluded from both Git and the Docker build context. Do not share or commit that secret; resolved Compose configuration output can contain environment values. Set the same variable in the environment when running the app outside Compose. The dashboard charts use Chart.js from a CDN and therefore need internet access in the browser.
