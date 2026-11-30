import sqlite3
from datetime import date

DB_PATH = "/app/instance/inventory.db"
SEED_TAG = "DEMO-SEED-20261130"

# Each entry: ingredient, quantity, supplier, purchase date, expiry date
PURCHASES = {
    "Flavours Restaurant": [
        ("rice", 20, "Sri Lakshmi Traders", "2026-11-20", "2026-12-10"),
        ("rice", 12, "Sri Lakshmi Traders", "2026-11-28", "2026-12-15"),
        ("Chicken", 12, "Fresh Poultry Supply", "2026-11-27", "2026-11-28"),
        ("Chicken", 8, "Fresh Poultry Supply", "2026-11-29", "2026-12-03"),
        ("Onions", 20, "Green Market Suppliers", "2026-11-22", "2026-12-05"),
        ("Onions", 15, "Green Market Suppliers", "2026-11-28", "2026-12-08"),
        ("Tomatoes", 15, "Green Market Suppliers", "2026-11-18", "2026-11-28"),
        ("Tomatoes", 12, "Green Market Suppliers", "2026-11-29", "2026-12-03"),
        ("Potatoes", 18, "Farm Fresh Wholesale", "2026-11-24", "2026-12-15"),
        ("Cooking oil", 20, "Southern Oil Distributors", "2026-11-20", "2027-02-20"),
        ("Spices", 6, "Spice World Traders", "2026-11-20", "2027-03-20"),
        ("All-purpose flour", 18, "Sri Lakshmi Traders", "2026-11-27", "2026-12-12"),
        ("Curd", 10, "Daily Dairy Supply", "2026-11-29", "2026-12-02"),
        ("Chillies", 7, "Green Market Suppliers", "2026-11-27", "2026-12-04"),
        ("Ginger", 4, "Farm Fresh Wholesale", "2026-11-25", "2026-12-05"),
        ("Garlic", 4, "Farm Fresh Wholesale", "2026-11-25", "2026-12-15"),
        ("Lentils", 8, "Sri Lakshmi Traders", "2026-11-22", "2027-02-22"),
        ("Salt", 10, "Sri Lakshmi Traders", "2026-11-20", "2027-05-20"),
        ("Coriander", 3, "Spice World Traders", "2026-11-27", "2026-12-05"),
    ],
    "Flavours Cafe": [
        ("Coffee beans", 15, "Bean House Supplies", "2026-11-20", "2027-02-20"),
        ("Coffee beans", 8, "Bean House Supplies", "2026-11-29", "2027-03-01"),
        ("Milk", 15, "Daily Dairy Supply", "2026-11-29", "2026-12-02"),
        ("Milk", 10, "Daily Dairy Supply", "2026-11-30", "2026-12-03"),
        ("Sugar", 12, "Sweet Supplies Co.", "2026-11-20", "2027-05-20"),
        ("Tea powder", 8, "Bean House Supplies", "2026-11-22", "2027-02-22"),
        ("All-purpose flour", 12, "Baker's Wholesale", "2026-11-25", "2026-12-10"),
        ("Bread", 10, "City Bakery Suppliers", "2026-11-26", "2026-11-28"),
        ("Bread", 8, "City Bakery Suppliers", "2026-11-30", "2026-12-03"),
        ("Eggs", 60, "Happy Farm Supplies", "2026-11-28", "2026-12-08"),
        ("Butter", 5, "Daily Dairy Supply", "2026-11-25", "2026-12-20"),
        ("Tomatoes", 7, "Green Market Suppliers", "2026-11-18", "2026-11-28"),
        ("Tomatoes", 6, "Green Market Suppliers", "2026-11-29", "2026-12-03"),
        ("Cheese", 4, "Daily Dairy Supply", "2026-11-27", "2026-12-12"),
    ],
}

# Each entry: ingredient, quantity, reason, date, description
WASTE = {
    "Flavours Restaurant": [
        ("rice", 1.0, "Preparation Waste", "2026-11-28", "Small quantity discarded during preparation."),
        ("Chicken", 1.0, "Expired", "2026-11-29", "Expired stock discarded."),
        ("Onions", 1.5, "Spoiled", "2026-11-29", "Spoiled onions removed during stock inspection."),
        ("Tomatoes", 2.0, "Expired", "2026-11-28", "Expired tomato batch discarded."),
        ("Potatoes", 0.8, "Preparation Waste", "2026-11-29", "Trimming and peeling waste."),
        ("Curd", 0.5, "Spoiled", "2026-11-29", "Spoiled dairy stock discarded."),
        ("Chillies", 0.3, "Preparation Waste", "2026-11-29", "Stems and damaged portions removed."),
        ("Ginger", 0.2, "Preparation Waste", "2026-11-29", "Peeling and trimming waste."),
        ("Coriander", 0.2, "Spoiled", "2026-11-29", "Wilted coriander discarded."),
    ],
    "Flavours Cafe": [
        ("Coffee beans", 0.3, "Preparation Waste", "2026-11-29", "Small quantity lost during preparation."),
        ("Milk", 1.0, "Spoiled", "2026-11-29", "Milk discarded after spoilage."),
        ("Sugar", 0.2, "Preparation Waste", "2026-11-29", "Handling loss."),
        ("Tea powder", 0.2, "Preparation Waste", "2026-11-29", "Preparation loss."),
        ("All-purpose flour", 0.5, "Preparation Waste", "2026-11-29", "Dough preparation waste."),
        ("Bread", 2.0, "Expired", "2026-11-29", "Unsuitable bread discarded after expiry."),
        ("Eggs", 3.0, "Spoiled", "2026-11-29", "Cracked and unsuitable eggs discarded."),
        ("Butter", 0.2, "Preparation Waste", "2026-11-29", "Preparation and handling loss."),
        ("Tomatoes", 0.8, "Spoiled", "2026-11-29", "Spoiled tomatoes discarded."),
        ("Cheese", 0.2, "Preparation Waste", "2026-11-29", "Preparation trimming waste."),
    ],
}

def main():
    today = date.today().isoformat()
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row

    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")

        organisations = {
            row["name"]: row["id"]
            for row in db.execute(
                "SELECT id, name FROM organisations"
            )
        }

        for name in PURCHASES:
            if name not in organisations:
                raise ValueError(f"Organisation not found: {name}")

        allowed = {"Expired", "Spoiled", "Preparation Waste"}
        added_purchases = 0
        added_waste = 0

        for organisation, rows in PURCHASES.items():
            oid = organisations[organisation]

            ingredients = {
                row["name"]: row["id"]
                for row in db.execute(
                    "SELECT id, name FROM ingredients WHERE organisation_id=?",
                    (oid,)
                )
            }

            for item, quantity, supplier, purchased, expiry in rows:
                if item not in ingredients:
                    raise ValueError(
                        f"Missing ingredient {item} in {organisation}"
                    )

                if purchased > today or expiry < purchased:
                    raise ValueError(f"Invalid purchase dates for {item}")

                ingredient_id = ingredients[item]

                existing = db.execute(
                    """SELECT id FROM purchases
                       WHERE organisation_id=? AND ingredient_id=?
                       AND quantity=? AND supplier=?
                       AND purchase_date=? AND expiry_date=?""",
                    (oid, ingredient_id, quantity, supplier, purchased, expiry)
                ).fetchone()

                if existing is None:
                    db.execute(
                        """INSERT INTO purchases
                           (organisation_id, ingredient_id, quantity,
                            supplier, purchase_date, expiry_date)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (oid, ingredient_id, quantity, supplier, purchased, expiry)
                    )
                    added_purchases += 1

        for organisation, rows in WASTE.items():
            oid = organisations[organisation]

            ingredients = {
                row["name"]: row["id"]
                for row in db.execute(
                    "SELECT id, name FROM ingredients WHERE organisation_id=?",
                    (oid,)
                )
            }

            for item, quantity, reason, waste_date, description in rows:
                if item not in ingredients or reason not in allowed:
                    raise ValueError(f"Invalid waste entry: {item}")

                if waste_date > today:
                    raise ValueError(f"Future waste date for {item}")

                ingredient_id = ingredients[item]
                marker = f"{SEED_TAG}: {organisation}: {item}: {reason}"

                existing = db.execute(
                    """SELECT id FROM waste_records
                       WHERE organisation_id=? AND note LIKE ?""",
                    (oid, marker + "%")
                ).fetchone()

                if existing is not None:
                    continue

                purchased = db.execute(
                    """SELECT COALESCE(SUM(quantity), 0) AS total
                       FROM purchases
                       WHERE organisation_id=? AND ingredient_id=?""",
                    (oid, ingredient_id)
                ).fetchone()["total"]

                wasted = db.execute(
                    """SELECT COALESCE(SUM(quantity), 0) AS total
                       FROM waste_records
                       WHERE organisation_id=? AND ingredient_id=?""",
                    (oid, ingredient_id)
                ).fetchone()["total"]

                if quantity > purchased - wasted:
                    raise ValueError(
                        f"Waste exceeds available purchased stock: {organisation} / {item}"
                    )

                db.execute(
                    """INSERT INTO waste_records
                       (organisation_id, ingredient_id, quantity,
                        reason, waste_date, note)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (oid, ingredient_id, quantity, reason, waste_date,
                     marker + " - " + description)
                )
                added_waste += 1

        db.commit()

        print("DEMO DATA SEED COMPLETED")
        print("New purchase records:", added_purchases)
        print("New waste records:", added_waste)

        for name, oid in organisations.items():
            counts = db.execute(
                """SELECT
                   (SELECT COUNT(*) FROM ingredients WHERE organisation_id=?) AS ingredients,
                   (SELECT COUNT(*) FROM purchases WHERE organisation_id=?) AS purchases,
                   (SELECT COUNT(*) FROM waste_records WHERE organisation_id=?) AS waste""",
                (oid, oid, oid)
            ).fetchone()
            print(name, dict(counts))

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    main()
