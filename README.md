# Restaurant Inventory Management SaaS

A multi-tenant restaurant inventory and waste management application built with **Python, Flask, SQLite, HTML, CSS and Docker**.

The application allows two independent customer organisations to use the same running service while keeping their inventory, purchases, waste records and reports separate.

## Features

- Organisation-specific login and dashboard
- Ingredient inventory management (add, edit and delete)
- Purchase records with supplier and expiry dates
- Waste tracking by reason, including expired, spoiled and preparation waste
- Expiry monitoring for expired, near-expiry and upcoming purchase batches
- Inventory, purchase, waste and expiry reports
- Server-side ingredient limits based on subscription plan
- Tenant isolation using the organisation ID stored in the authenticated session
- Persistent SQLite database using a Docker named volume

## Technology stack

| Component | Technology |
|---|---|
| Backend | Python and Flask |
| Database | SQLite |
| Frontend | HTML, CSS and JavaScript |
| Charts | Chart.js |
| Containerisation | Docker |
| Deployment | Docker Compose |

## Demo organisations and accounts

The application initialises two demonstration organisations when it starts.

| Organisation | Plan | Ingredient limit | Username | Password |
|---|---|---:|---|---|
| Flavours Restaurant | Starter Plan | 15 | `restaurant` | `restaurant123` |
| Flavours Cafe | Growth Plan | 25 | `cafe` | `cafe123` |

These credentials are provided for local coursework demonstration only. Do not use them for a public production deployment.

## Run with Docker (recommended)

### Requirements

- Ubuntu or another Linux environment
- Docker Engine
- Docker Compose

### 1. Clone the repository

```bash
git clone https://github.com/Jeru1302/Restaurant-Inventory-SaaS.git
cd Restaurant-Inventory-SaaS
```

### 2. Create the application secret

Generate a random secret key and save it in a local `.env` file:

```bash
python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))" > .env
```

The `.env` file is local configuration and is excluded from Git.

### 3. Build and start the application

```bash
docker-compose up -d --build
```

If your Docker installation uses the newer Compose plugin, use:

```bash
docker compose up -d --build
```

### 4. Check the application

```bash
docker-compose ps
docker-compose logs web
```

Open the application in a browser:

```text
http://localhost:5000/login
```

If the browser is outside the Linux VM, use the VM's reachable IP address with port `5000`, depending on the virtual machine's network configuration.

### 5. Stop the application

```bash
docker-compose down
```

The named database volume is retained when the application is stopped this way.

**Important:** Do not run `docker-compose down -v` unless you intend to delete the persistent database volume and its data.

## Run locally without Docker (optional)

### Requirements

- Python 3
- pip

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

Set a secret key and start Flask:

```bash
export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
python3 app.py
```

Open:

```text
http://localhost:5000/login
```

On Windows PowerShell, set the key with:

```powershell
$env:SECRET_KEY = (python -c "import secrets; print(secrets.token_hex(32))")
python app.py
```

## Application pages

| Page | Function |
|---|---|
| `/login` | Sign in to an organisation |
| `/dashboard` | Organisation overview, plan and inventory summary |
| `/ingredients` | Manage ingredients |
| `/purchases` | Record and review purchases |
| `/waste` | Record and review waste |
| `/expiry` | View expired, near-expiry and upcoming purchase batches |
| `/reports` | Review inventory, purchase, waste and expiry reports |

## Tenant isolation and plan enforcement

The application uses a shared Flask application and SQLite database for both organisations.

After successful login, the server stores the authenticated user's organisation ID in the session. Data queries and operations use that organisation ID to restrict access to its own records.

The server checks the organisation's ingredient count before allowing a new ingredient to be created.

- **Starter Plan:** maximum 15 ingredients.
- **Growth Plan:** maximum 25 ingredients.

The plan limit is enforced by the server, not just by the interface.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/login` | Authenticate an organisation user |
| POST | `/logout` | End the current session |
| GET | `/api/organisation` | Return the signed-in organisation's plan details |
| GET | `/api/ingredients` | List the signed-in organisation's ingredients |
| POST | `/api/ingredients` | Add an ingredient within the organisation's plan limit |

The organisation ID is taken from the authenticated session. It is not accepted from the client as the authority for selecting another organisation's data.

## Database and persistence

The application uses SQLite at:

```text
instance/inventory.db
```

When the application starts, it creates the required tables and initialises the two demonstration organisations and user accounts.

In Docker deployment, the database is stored in the named volume:

```text
restaurant_inventory_data
```

The volume is mounted at `/app/instance`, so application data remains available after the container is stopped and restarted.

A fresh clone does not include the local database file. The application creates a new database on first startup.

## Testing performed

The following acceptance checks were performed:

1. **Normal use:** Both organisations logged in and used their own inventory and related application features.
2. **Tenant isolation:** A record belonging to one organisation was not accessible using the other organisation's session.
3. **Plan limit:** The Restaurant Starter Plan rejected an additional ingredient after reaching 15, while the Café Growth Plan allowed ingredients up to its limit of 25.

Test results and screenshots are submitted separately as practical-work evidence.

## Project files

```text
Restaurant-Inventory-SaaS/
├── app.py
├── schema.sql
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── docker-entrypoint.sh
├── seed_demo_data.py
├── static/
│   └── style.css
└── templates/
    ├── base.html
    ├── dashboard.html
    ├── edit_ingredient.html
    ├── edit_purchase.html
    ├── expiry.html
    ├── inventory.html
    ├── login.html
    ├── purchases.html
    ├── reports.html
    └── waste.html
```

## Notes

- The project uses synthetic demonstration data for coursework.
- The dashboard charts load Chart.js from a CDN and require browser internet access.
- The demo credentials and default configuration are for local testing, not production use.
- A strong, private `SECRET_KEY` must be configured before starting the application.
