"""Restaurant Inventory Management System: small Flask starter application."""

import os
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import wraps
from math import isfinite
from pathlib import Path

from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("DATABASE_PATH", BASE_DIR / "instance" / "inventory.db"))
SCHEMA = BASE_DIR / "schema.sql"

app = Flask(__name__)
secret_key = os.environ.get("SECRET_KEY", "")
if len(secret_key) < 32:
    raise RuntimeError(
        "Set SECRET_KEY to a random value at least 32 characters long before starting the application."
    )
app.secret_key = secret_key


def get_db():
    """Open one SQLite connection for the current request."""
    if "db" not in g:
        DATABASE.parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.context_processor
def inject_current_organisation():
    organisation_id = session.get("organisation_id")
    if organisation_id is None:
        return {}
    organisation = get_db().execute(
        "SELECT id, name, plan_name FROM organisations WHERE id = ?", (organisation_id,)
    ).fetchone()
    return {"current_organisation": organisation}


def init_db():
    """Create tables, rename the existing demo organisations, and seed accounts."""
    db = get_db()
    db.executescript(SCHEMA.read_text(encoding="utf-8"))
    waste_columns = {row["name"] for row in db.execute("PRAGMA table_info(waste_records)")}
    if "note" not in waste_columns:
        db.execute("ALTER TABLE waste_records ADD COLUMN note TEXT NOT NULL DEFAULT ''")
    demo_organisations = [
        ("Restaurant", "Flavours Restaurant", "Starter Plan", 15, "restaurant", "restaurant123"),
        ("Café", "Flavours Cafe", "Growth Plan", 25, "cafe", "cafe123"),
    ]
    db.execute("BEGIN IMMEDIATE")
    for old_name, new_name, plan, limit, username, password in demo_organisations:
        user = db.execute(
            "SELECT id, organisation_id FROM users WHERE username = ?", (username,)
        ).fetchone()
        if user is not None:
            organisation_id = user["organisation_id"]
        else:
            organisation = db.execute(
                "SELECT id FROM organisations WHERE name IN (?, ?) "
                "ORDER BY CASE WHEN name = ? THEN 0 ELSE 1 END LIMIT 1",
                (old_name, new_name, new_name),
            ).fetchone()
            if organisation is None:
                cursor = db.execute(
                    "INSERT INTO organisations (name, plan_name, ingredient_limit) VALUES (?, ?, ?)",
                    (new_name, plan, limit),
                )
                organisation_id = cursor.lastrowid
            else:
                organisation_id = organisation["id"]
            db.execute(
                "INSERT INTO users (organisation_id, username, password_hash) VALUES (?, ?, ?)",
                (organisation_id, username, generate_password_hash(password)),
            )
        # Updating the existing row preserves its ID and all related records.
        db.execute(
            "UPDATE organisations SET name = ?, plan_name = ?, ingredient_limit = ? WHERE id = ?",
            (new_name, plan, limit, organisation_id),
        )
    db.commit()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "organisation_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Please sign in first."}), 401
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if "organisation_id" in session:
            return redirect(url_for("dashboard"))
        return render_template("login.html")

    is_json_request = request.is_json
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = request.form
    username = data.get("username", "")
    password = data.get("password", "")
    if not isinstance(username, str) or not isinstance(password, str):
        if is_json_request:
            return jsonify({"error": "Incorrect username or password."}), 401
        return render_template("login.html", error="Enter a valid username and password."), 400
    username = username.strip()
    user = get_db().execute(
        "SELECT users.id, users.organisation_id, users.password_hash, organisations.name "
        "FROM users JOIN organisations ON organisations.id = users.organisation_id "
        "WHERE users.username = ?",
        (username,),
    ).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        if is_json_request:
            return jsonify({"error": "Incorrect username or password."}), 401
        return render_template("login.html", error="Incorrect username or password."), 401

    session.clear()
    session["user_id"] = user["id"]
    session["organisation_id"] = user["organisation_id"]
    if not is_json_request:
        return redirect(url_for("dashboard"))
    return jsonify({"message": "Signed in.", "organisation": user["name"]})


@app.post("/logout")
def logout():
    session.clear()
    if not request.is_json:
        return redirect(url_for("login"))
    return jsonify({"message": "Signed out."})


@app.get("/")
def home():
    if "organisation_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.get("/dashboard")
@login_required
def dashboard():
    organisation_id = session["organisation_id"]
    db = get_db()
    organisation = db.execute(
        "SELECT name, plan_name, ingredient_limit FROM organisations WHERE id = ?",
        (organisation_id,),
    ).fetchone()
    ingredient_count = db.execute(
        "SELECT COUNT(*) FROM ingredients WHERE organisation_id = ?", (organisation_id,)
    ).fetchone()[0]
    expiry = get_expiry_summary(organisation_id)
    report_snapshot = get_report_snapshot(organisation_id)
    chart_data = get_dashboard_chart_data(organisation_id)
    return render_template(
        "dashboard.html",
        organisation=organisation,
        ingredient_count=ingredient_count,
        report_snapshot=report_snapshot,
        chart_data=chart_data,
        **expiry,
    )


@app.get("/ingredients")
@login_required
def inventory_page():
    organisation_id = session["organisation_id"]
    db = get_db()
    organisation = db.execute(
        "SELECT ingredient_limit FROM organisations WHERE id = ?", (organisation_id,)
    ).fetchone()
    ingredients = db.execute(
        "SELECT id, name, unit FROM ingredients WHERE organisation_id = ? ORDER BY name",
        (organisation_id,),
    ).fetchall()
    return render_template(
        "inventory.html",
        ingredients=ingredients,
        ingredient_count=len(ingredients),
        ingredient_limit=organisation["ingredient_limit"],
    )


@app.get("/purchases")
@login_required
def purchases_page():
    organisation_id = session["organisation_id"]
    db = get_db()
    ingredients = db.execute(
        "SELECT id, name, unit FROM ingredients WHERE organisation_id = ? ORDER BY name",
        (organisation_id,),
    ).fetchall()
    purchases = db.execute(
        "SELECT p.id, i.name AS ingredient_name, i.unit, p.quantity, p.supplier, "
        "p.purchase_date, p.expiry_date "
        "FROM purchases AS p "
        "JOIN ingredients AS i ON i.id = p.ingredient_id "
        "AND i.organisation_id = p.organisation_id "
        "WHERE p.organisation_id = ? "
        "ORDER BY p.purchase_date DESC, p.id DESC",
        (organisation_id,),
    ).fetchall()
    return render_template("purchases.html", ingredients=ingredients, purchases=purchases)


def validate_purchase_form(form, organisation_id):
    """Return cleaned purchase fields, or a simple validation message."""
    ingredient_id = form.get("ingredient_id", "")
    quantity_text = form.get("quantity", "").strip()
    supplier = form.get("supplier", "").strip()
    purchase_date_text = form.get("purchase_date", "").strip()
    expiry_date_text = form.get("expiry_date", "").strip()

    if not all((ingredient_id, quantity_text, supplier, purchase_date_text, expiry_date_text)):
        return None, "Complete all purchase fields."
    if len(supplier) > 120:
        return None, "Supplier name must be 120 characters or fewer."

    try:
        ingredient_id = int(ingredient_id)
    except (TypeError, ValueError):
        return None, "Choose an ingredient from your inventory."
    ingredient = get_db().execute(
        "SELECT id FROM ingredients WHERE id = ? AND organisation_id = ?",
        (ingredient_id, organisation_id),
    ).fetchone()
    if ingredient is None:
        return None, "Choose an ingredient from your organisation's inventory."

    try:
        quantity = float(quantity_text)
    except (TypeError, ValueError):
        return None, "Quantity must be a number greater than zero."
    if not isfinite(quantity) or quantity <= 0:
        return None, "Quantity must be a finite number greater than zero."

    try:
        purchase_date = date.fromisoformat(purchase_date_text)
        expiry_date = date.fromisoformat(expiry_date_text)
    except ValueError:
        return None, "Enter valid purchase and expiry dates."
    if purchase_date.isoformat() != purchase_date_text or expiry_date.isoformat() != expiry_date_text:
        return None, "Enter dates in YYYY-MM-DD format."
    if expiry_date < purchase_date:
        return None, "Expiry date cannot be earlier than the purchase date."

    return {
        "ingredient_id": ingredient_id,
        "quantity": quantity,
        "supplier": supplier,
        "purchase_date": purchase_date_text,
        "expiry_date": expiry_date_text,
    }, None


@app.post("/purchases/add")
@login_required
def add_purchase():
    organisation_id = session["organisation_id"]
    purchase, error = validate_purchase_form(request.form, organisation_id)
    if error:
        flash(error, "error")
        return redirect(url_for("purchases_page"))
    db = get_db()
    try:
        db.execute(
            "INSERT INTO purchases "
            "(organisation_id, ingredient_id, quantity, supplier, purchase_date, expiry_date) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                organisation_id,
                purchase["ingredient_id"],
                purchase["quantity"],
                purchase["supplier"],
                purchase["purchase_date"],
                purchase["expiry_date"],
            ),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        flash("The purchase could not be saved. Check that the selected ingredient is still available.", "error")
        return redirect(url_for("purchases_page"))
    flash("Purchase recorded.", "success")
    return redirect(url_for("purchases_page"))


@app.route("/purchases/<int:purchase_id>/edit", methods=["GET", "POST"])
@login_required
def edit_purchase(purchase_id):
    organisation_id = session["organisation_id"]
    db = get_db()
    purchase = db.execute(
        "SELECT id, ingredient_id, quantity, supplier, purchase_date, expiry_date "
        "FROM purchases WHERE id = ? AND organisation_id = ?",
        (purchase_id, organisation_id),
    ).fetchone()
    if purchase is None:
        return "Purchase not found.", 404
    ingredients = db.execute(
        "SELECT id, name, unit FROM ingredients WHERE organisation_id = ? ORDER BY name",
        (organisation_id,),
    ).fetchall()

    if request.method == "POST":
        updated, error = validate_purchase_form(request.form, organisation_id)
        if error:
            flash(error, "error")
            return redirect(url_for("edit_purchase", purchase_id=purchase_id))
        try:
            db.execute(
                "UPDATE purchases SET ingredient_id = ?, quantity = ?, supplier = ?, "
                "purchase_date = ?, expiry_date = ? "
                "WHERE id = ? AND organisation_id = ?",
                (
                    updated["ingredient_id"],
                    updated["quantity"],
                    updated["supplier"],
                    updated["purchase_date"],
                    updated["expiry_date"],
                    purchase_id,
                    organisation_id,
                ),
            )
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            flash("The purchase could not be updated. Check the selected ingredient.", "error")
            return redirect(url_for("edit_purchase", purchase_id=purchase_id))
        flash("Purchase updated.", "success")
        return redirect(url_for("purchases_page"))

    return render_template("edit_purchase.html", purchase=purchase, ingredients=ingredients)


def get_expiry_summary(organisation_id, today=None):
    """Group individual purchase batches by expiry date for one organisation."""
    today = today or date.today()
    rows = get_db().execute(
        "SELECT p.id AS purchase_id, p.ingredient_id, i.name AS ingredient_name, i.unit, "
        "p.quantity, p.supplier, p.purchase_date, p.expiry_date "
        "FROM purchases AS p "
        "JOIN ingredients AS i ON i.id = p.ingredient_id "
        "AND i.organisation_id = p.organisation_id "
        "WHERE p.organisation_id = ? "
        "ORDER BY p.expiry_date, p.id",
        (organisation_id,),
    ).fetchall()

    expired_batches = []
    expiring_soon_batches = []
    upcoming_batches = []
    for row in rows:
        batch = dict(row)
        expiry_date = date.fromisoformat(batch["expiry_date"])
        days_left = (expiry_date - today).days
        batch["days_left"] = days_left
        if days_left < 0:
            batch["status"] = "Expired"
            batch["status_type"] = "expired"
            expired_batches.append(batch)
        elif days_left <= 3:
            batch["status"] = "Expires today" if days_left == 0 else (
                f"Expires in {days_left} day" if days_left == 1 else f"Expires in {days_left} days"
            )
            batch["status_type"] = "soon"
            expiring_soon_batches.append(batch)
        else:
            batch["status"] = f"In {days_left} days"
            batch["status_type"] = "upcoming"
            upcoming_batches.append(batch)

    return {
        "expiry_today": today.isoformat(),
        "expired_batches": expired_batches,
        "expiring_soon_batches": expiring_soon_batches,
        "upcoming_batches": upcoming_batches,
        "all_expiry_batches": expired_batches + expiring_soon_batches + upcoming_batches,
    }


@app.get("/expiry")
@login_required
def expiry_page():
    expiry = get_expiry_summary(session["organisation_id"])
    return render_template("expiry.html", **expiry)


def get_report_snapshot(organisation_id):
    db = get_db()
    purchase_count = db.execute(
        "SELECT COUNT(*) FROM purchases WHERE organisation_id = ?", (organisation_id,)
    ).fetchone()[0]
    waste = db.execute(
        "SELECT COUNT(*) AS count, COALESCE(SUM(quantity), 0) AS quantity "
        "FROM waste_records WHERE organisation_id = ?",
        (organisation_id,),
    ).fetchone()
    return {
        "purchase_count": purchase_count,
        "waste_count": waste["count"],
        "waste_quantity": waste["quantity"],
    }


def get_report_data(organisation_id, start_date=None, end_date=None):
    """Calculate tenant-scoped inventory, purchase, and waste reports."""
    db = get_db()
    inventory = db.execute(
        "SELECT i.id, i.name, i.unit, COALESCE(p.quantity, 0) AS purchased, "
        "COALESCE(w.quantity, 0) AS wasted, "
        "COALESCE(p.quantity, 0) - COALESCE(w.quantity, 0) AS available "
        "FROM ingredients AS i "
        "LEFT JOIN (SELECT organisation_id, ingredient_id, SUM(quantity) AS quantity "
        "FROM purchases WHERE organisation_id = ? GROUP BY organisation_id, ingredient_id) AS p "
        "ON p.organisation_id = i.organisation_id AND p.ingredient_id = i.id "
        "LEFT JOIN (SELECT organisation_id, ingredient_id, SUM(quantity) AS quantity "
        "FROM waste_records WHERE organisation_id = ? GROUP BY organisation_id, ingredient_id) AS w "
        "ON w.organisation_id = i.organisation_id AND w.ingredient_id = i.id "
        "WHERE i.organisation_id = ? ORDER BY i.name",
        (organisation_id, organisation_id, organisation_id),
    ).fetchall()

    purchases = db.execute(
        "SELECT i.id AS ingredient_id, i.name AS ingredient_name, i.unit, "
        "COUNT(p.id) AS purchase_count, COALESCE(SUM(p.quantity), 0) AS quantity "
        "FROM ingredients AS i "
        "LEFT JOIN purchases AS p ON p.ingredient_id = i.id "
        "AND p.organisation_id = i.organisation_id "
        "WHERE i.organisation_id = ? "
        "GROUP BY i.id, i.name, i.unit ORDER BY i.name",
        (organisation_id,),
    ).fetchall()
    purchase_totals = db.execute(
        "SELECT COUNT(*) AS purchase_count, COALESCE(SUM(quantity), 0) AS quantity "
        "FROM purchases WHERE organisation_id = ?",
        (organisation_id,),
    ).fetchone()

    waste_conditions = ["organisation_id = ?"]
    waste_parameters = [organisation_id]
    if start_date:
        waste_conditions.append("waste_date >= ?")
        waste_parameters.append(start_date)
    if end_date:
        waste_conditions.append("waste_date <= ?")
        waste_parameters.append(end_date)
    waste_where = " AND ".join(waste_conditions)

    waste_totals = db.execute(
        f"SELECT COUNT(*) AS waste_count, COALESCE(SUM(quantity), 0) AS quantity "
        f"FROM waste_records WHERE {waste_where}",
        waste_parameters,
    ).fetchone()
    waste_by_reason = {reason: {"count": 0, "quantity": 0} for reason in WASTE_REASONS}
    for row in db.execute(
        f"SELECT reason, COUNT(*) AS count, COALESCE(SUM(quantity), 0) AS quantity "
        f"FROM waste_records WHERE {waste_where} GROUP BY reason",
        waste_parameters,
    ).fetchall():
        if row["reason"] in waste_by_reason:
            waste_by_reason[row["reason"]] = {
                "count": row["count"],
                "quantity": row["quantity"],
            }
    waste_by_ingredient = db.execute(
        "SELECT i.id AS ingredient_id, i.name AS ingredient_name, i.unit, "
        "COUNT(w.id) AS waste_count, COALESCE(SUM(w.quantity), 0) AS quantity "
        "FROM ingredients AS i "
        "LEFT JOIN waste_records AS w ON w.ingredient_id = i.id "
        "AND w.organisation_id = i.organisation_id "
        + ("AND w.waste_date >= ? " if start_date else "")
        + ("AND w.waste_date <= ? " if end_date else "")
        + "WHERE i.organisation_id = ? GROUP BY i.id, i.name, i.unit ORDER BY i.name",
        ([start_date] if start_date else [])
        + ([end_date] if end_date else [])
        + [organisation_id],
    ).fetchall()

    return {
        "inventory_report": inventory,
        "purchase_report": purchases,
        "purchase_totals": purchase_totals,
        "waste_totals": waste_totals,
        "waste_by_reason": waste_by_reason,
        "waste_by_ingredient": waste_by_ingredient,
    }


def get_dashboard_chart_data(organisation_id):
    """Build chart labels and values only from the signed-in organisation."""
    report_data = get_report_data(organisation_id)
    inventory = [
        {
            "label": f"{row['name']} ({row['unit']})",
            "name": row["name"],
            "unit": row["unit"],
            "value": float(row["available"]),
        }
        for row in report_data["inventory_report"]
    ]
    waste_labels = list(WASTE_REASONS)
    waste_values = [
        float(report_data["waste_by_reason"][reason]["quantity"])
        for reason in waste_labels
    ]

    rows = get_db().execute(
        "SELECT i.id AS ingredient_id, i.name AS ingredient_name, i.unit, p.purchase_date, "
        "SUM(p.quantity) AS quantity "
        "FROM purchases AS p "
        "JOIN ingredients AS i ON i.id = p.ingredient_id "
        "AND i.organisation_id = p.organisation_id "
        "WHERE p.organisation_id = ? "
        "GROUP BY i.id, i.name, i.unit, p.purchase_date "
        "ORDER BY p.purchase_date, i.name",
        (organisation_id,),
    ).fetchall()
    trend_dates = sorted({row["purchase_date"] for row in rows})
    trend_series = {}
    for row in rows:
        key = (row["ingredient_id"], row["ingredient_name"], row["unit"])
        trend_series.setdefault(key, {})[row["purchase_date"]] = float(row["quantity"])
    purchase_trends = {
        "labels": trend_dates,
        "datasets": [
            {
                "label": f"{name} ({unit})",
                "data": [daily_values.get(day) for day in trend_dates],
            }
            for (_ingredient_id, name, unit), daily_values in trend_series.items()
        ],
    }
    return {
        "inventory_distribution": inventory,
        "waste_breakdown": {"labels": waste_labels, "values": waste_values},
        "purchase_trends": purchase_trends,
    }


@app.get("/reports")
@login_required
def reports_page():
    start_text = request.args.get("start_date", "").strip()
    end_text = request.args.get("end_date", "").strip()
    start_date = end_date = None
    try:
        if start_text:
            start_date = date.fromisoformat(start_text)
            if start_date.isoformat() != start_text:
                raise ValueError
        if end_text:
            end_date = date.fromisoformat(end_text)
            if end_date.isoformat() != end_text:
                raise ValueError
    except ValueError:
        flash("Enter report dates in YYYY-MM-DD format.", "error")
        return redirect(url_for("reports_page"))
    if start_date and end_date and start_date > end_date:
        flash("The start date must be on or before the end date.", "error")
        return redirect(url_for("reports_page"))

    organisation_id = session["organisation_id"]
    data = get_report_data(
        organisation_id,
        start_date.isoformat() if start_date else None,
        end_date.isoformat() if end_date else None,
    )
    expiry = get_expiry_summary(organisation_id)
    return render_template(
        "reports.html",
        start_date=start_text,
        end_date=end_text,
        expiry=expiry,
        **data,
    )


WASTE_REASONS = ("Expired", "Spoiled", "Preparation Waste")


def get_available_stock(db, organisation_id, ingredient_id):
    """Calculate stock from this organisation's purchases minus recorded waste."""
    ingredient = db.execute(
        "SELECT id, name, unit FROM ingredients WHERE id = ? AND organisation_id = ?",
        (ingredient_id, organisation_id),
    ).fetchone()
    if ingredient is None:
        return None
    purchase_rows = db.execute(
        "SELECT quantity FROM purchases WHERE organisation_id = ? AND ingredient_id = ?",
        (organisation_id, ingredient_id),
    ).fetchall()
    waste_rows = db.execute(
        "SELECT quantity FROM waste_records WHERE organisation_id = ? AND ingredient_id = ?",
        (organisation_id, ingredient_id),
    ).fetchall()
    purchased = sum((Decimal(str(row["quantity"])) for row in purchase_rows), Decimal("0"))
    wasted = sum((Decimal(str(row["quantity"])) for row in waste_rows), Decimal("0"))
    return {**dict(ingredient), "available": purchased - wasted}


def waste_page_data(organisation_id):
    db = get_db()
    ingredients = db.execute(
        "SELECT id, name, unit FROM ingredients WHERE organisation_id = ? ORDER BY name",
        (organisation_id,),
    ).fetchall()
    available_stock = {
        ingredient["id"]: get_available_stock(db, organisation_id, ingredient["id"])["available"]
        for ingredient in ingredients
    }
    records = db.execute(
        "SELECT w.id, i.name AS ingredient_name, i.unit, w.quantity, w.waste_date, w.reason, w.note "
        "FROM waste_records AS w "
        "JOIN ingredients AS i ON i.id = w.ingredient_id "
        "AND i.organisation_id = w.organisation_id "
        "WHERE w.organisation_id = ? "
        "ORDER BY w.waste_date DESC, w.id DESC",
        (organisation_id,),
    ).fetchall()
    return ingredients, available_stock, records


@app.get("/waste")
@login_required
def waste_page():
    ingredients, available_stock, records = waste_page_data(session["organisation_id"])
    return render_template(
        "waste.html",
        ingredients=ingredients,
        available_stock=available_stock,
        records=records,
        reasons=WASTE_REASONS,
    )


@app.post("/waste/add")
@login_required
def add_waste():
    organisation_id = session["organisation_id"]
    form = request.form
    ingredient_text = form.get("ingredient_id", "").strip()
    quantity_text = form.get("quantity", "").strip()
    waste_date_text = form.get("waste_date", "").strip()
    reason = form.get("reason", "").strip()
    note = form.get("note", "").strip()

    if not all((ingredient_text, quantity_text, waste_date_text, reason)):
        flash("Choose an ingredient, quantity, date, and reason.", "error")
        return redirect(url_for("waste_page"))
    if len(note) > 500:
        flash("The note must be 500 characters or fewer.", "error")
        return redirect(url_for("waste_page"))
    if reason not in WASTE_REASONS:
        flash("Choose one of the listed waste reasons.", "error")
        return redirect(url_for("waste_page"))

    try:
        ingredient_id = int(ingredient_text)
    except ValueError:
        flash("Choose an ingredient from your inventory.", "error")
        return redirect(url_for("waste_page"))
    try:
        quantity = Decimal(quantity_text)
    except InvalidOperation:
        flash("Quantity must be a number greater than zero.", "error")
        return redirect(url_for("waste_page"))
    if not quantity.is_finite() or quantity <= 0:
        flash("Quantity must be a finite number greater than zero.", "error")
        return redirect(url_for("waste_page"))
    try:
        quantity_value = float(quantity)
    except OverflowError:
        quantity_value = float("inf")
    if not isfinite(quantity_value) or quantity_value <= 0:
        flash("Quantity is outside the supported range.", "error")
        return redirect(url_for("waste_page"))
    try:
        waste_date = date.fromisoformat(waste_date_text)
    except ValueError:
        flash("Enter a valid waste date.", "error")
        return redirect(url_for("waste_page"))
    if waste_date.isoformat() != waste_date_text:
        flash("Enter the waste date in YYYY-MM-DD format.", "error")
        return redirect(url_for("waste_page"))

    db = get_db()
    db.execute("BEGIN IMMEDIATE")
    stock = get_available_stock(db, organisation_id, ingredient_id)
    if stock is None:
        db.rollback()
        flash("Choose an ingredient from your organisation's inventory.", "error")
        return redirect(url_for("waste_page"))
    if quantity > stock["available"]:
        db.rollback()
        flash(
            f"Only {stock['available']:g} {stock['unit']} of {stock['name']} is available.",
            "error",
        )
        return redirect(url_for("waste_page"))

    try:
        db.execute(
            "INSERT INTO waste_records "
            "(organisation_id, ingredient_id, quantity, reason, waste_date, note) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (organisation_id, ingredient_id, quantity_value, reason, waste_date_text, note),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        flash("The waste record could not be saved. Please check the form and try again.", "error")
        return redirect(url_for("waste_page"))
    flash("Waste record saved.", "success")
    return redirect(url_for("waste_page"))


@app.post("/ingredients/add")
@login_required
def add_ingredient_form():
    name = request.form.get("name", "").strip()
    unit = request.form.get("unit", "").strip()
    if not name or not unit:
        flash("Enter both an ingredient name and a unit.", "error")
        return redirect(url_for("inventory_page"))
    try:
        create_ingredient(session["organisation_id"], name, unit)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("inventory_page"))
    flash(f"{name} was added to your inventory.", "success")
    return redirect(url_for("inventory_page"))


@app.route("/ingredients/<int:ingredient_id>/edit", methods=["GET", "POST"])
@login_required
def edit_ingredient(ingredient_id):
    db = get_db()
    organisation_id = session["organisation_id"]
    ingredient = db.execute(
        "SELECT id, name, unit FROM ingredients WHERE id = ? AND organisation_id = ?",
        (ingredient_id, organisation_id),
    ).fetchone()
    if ingredient is None:
        return "Ingredient not found.", 404

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        unit = request.form.get("unit", "").strip()
        if not name or not unit:
            flash("Enter both an ingredient name and a unit.", "error")
        else:
            try:
                db.execute(
                    "UPDATE ingredients SET name = ?, unit = ? "
                    "WHERE id = ? AND organisation_id = ?",
                    (name, unit, ingredient_id, organisation_id),
                )
                db.commit()
                flash(f"{name} was updated.", "success")
                return redirect(url_for("inventory_page"))
            except sqlite3.IntegrityError:
                db.rollback()
                flash("An ingredient with that name already exists.", "error")
        ingredient = {"id": ingredient_id, "name": name, "unit": unit}

    return render_template("edit_ingredient.html", ingredient=ingredient)


@app.post("/ingredients/<int:ingredient_id>/delete")
@login_required
def delete_ingredient(ingredient_id):
    db = get_db()
    try:
        cursor = db.execute(
            "DELETE FROM ingredients WHERE id = ? AND organisation_id = ?",
            (ingredient_id, session["organisation_id"]),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        flash("This ingredient has purchase or waste history and cannot be deleted.", "error")
        return redirect(url_for("inventory_page"))
    if cursor.rowcount == 0:
        return "Ingredient not found.", 404
    flash("Ingredient deleted.", "success")
    return redirect(url_for("inventory_page"))


def create_ingredient(organisation_id, name, unit):
    """Add an ingredient within the tenant's plan limit."""
    db = get_db()
    organisation = db.execute(
        "SELECT ingredient_limit FROM organisations WHERE id = ?", (organisation_id,)
    ).fetchone()
    if organisation is None:
        raise ValueError("Organisation not found.")
    db.execute("BEGIN IMMEDIATE")
    count = db.execute(
        "SELECT COUNT(*) FROM ingredients WHERE organisation_id = ?", (organisation_id,)
    ).fetchone()[0]
    if count >= organisation["ingredient_limit"]:
        db.rollback()
        raise ValueError("This organisation has reached its plan ingredient limit.")
    try:
        cursor = db.execute(
            "INSERT INTO ingredients (organisation_id, name, unit) VALUES (?, ?, ?)",
            (organisation_id, name, unit),
        )
        db.commit()
    except sqlite3.IntegrityError as error:
        db.rollback()
        raise ValueError("An ingredient with this name already exists.") from error
    return cursor.lastrowid


@app.get("/api/ingredients")
@login_required
def list_ingredients():
    # The organisation ID always comes from the signed-in session, never a URL.
    rows = get_db().execute(
        "SELECT id, name, unit FROM ingredients WHERE organisation_id = ? ORDER BY name",
        (session["organisation_id"],),
    ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.post("/api/ingredients")
@login_required
def add_ingredient():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = request.form
    name = data.get("name", "")
    unit = data.get("unit", "")
    if not isinstance(name, str) or not isinstance(unit, str):
        return jsonify({"error": "Ingredient name and unit are required."}), 400
    name = name.strip()
    unit = unit.strip()
    if not name or not unit:
        return jsonify({"error": "Ingredient name and unit are required."}), 400

    try:
        ingredient_id = create_ingredient(session["organisation_id"], name, unit)
    except ValueError as error:
        return jsonify({"error": str(error)}), 409
    return jsonify({"id": ingredient_id, "name": name, "unit": unit}), 201


@app.get("/api/organisation")
@login_required
def organisation_details():
    row = get_db().execute(
        "SELECT name, plan_name, ingredient_limit FROM organisations WHERE id = ?",
        (session["organisation_id"],),
    ).fetchone()
    return jsonify(dict(row))


if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
