"""Generate reproducible fictional SKU and daily inventory/sales data."""
# Synthetic-data generator with CLI, seeded randomness, CSV export and local SQLite.
import argparse
import csv
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

# Locate schema scripts and generated output relative to this file.
ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "analytics.sqlite"
# Fixed 91-day demonstration period: September through November 2026.
START = date(2026, 9, 1)
DAYS = 91

# Build repeatable fictional master data and daily facts; optional CSV snapshots.
def generate(db_path=DB, seed=42, export_csv=False):
    # Seed a private RNG so identical parameters reproduce the same synthetic result.
    rng = random.Random(seed)
    # Create the destination parent; build a staging database rather than modifying the published one.
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # Build into a temporary database and replace only after a successful commit.
    # Discard an incomplete temporary file before rebuilding.
    tmp = db_path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    # Six fictional product families: prefix, name, category, unit cost/price, base daily demand and lead time.
    specs = [
        ("TS", "Футболка Basic", "Футболки", 480, 1390, 9, 12),
        ("HD", "Худи Urban", "Худи", 1200, 2990, 6, 18),
        ("JN", "Джинсы Straight", "Джинсы", 1450, 3290, 5, 21),
        ("SW", "Свитшот Soft", "Свитшоты", 950, 2390, 7, 15),
        ("TR", "Брюки Relax", "Брюки", 1050, 2690, 4, 20),
        ("LS", "Лонгслив Everyday", "Лонгсливы", 620, 1690, 8, 14),
    ]
    # Accumulate master rows separately from daily inventory/sales fact rows.
    products, facts = [], []
    # Combine every product family with 3 sizes and 2 colors: 36 unique SKU variants.
    for prefix, name, category, cost, price, demand, lead in specs:
        for size in ("S","M","L"):
            for color in ("чёрный","бежевый"):
                # Construct a stable SKU key and append product attributes and fixed sample commission rate.
                sku = f"{prefix}-{size}-{('BL' if color=='чёрный' else 'BE')}"
                products.append((sku,name,category,size,color,cost,price,0.19,lead))
                # Vary baseline demand by size and color to create meaningful SKU differences.
                rate = demand * (1.25 if size=="M" else 0.85) * (1.15 if color=="чёрный" else 0.8)
                # Simulated imperfect replenishment yields healthy, slow and stockout SKUs.
                # Create initial inventory, receipt cycle and varying supply intensity for each SKU.
                stock = rng.randint(35, 180)
                cycle = rng.choice([10,14,21,28])
                supply = rng.uniform(0.55,1.45)
                # Simulate one calendar day per row per SKU; propagate each day's closing stock.
                for i in range(DAYS):
                    day = START + timedelta(days=i)
                    # Opening stock equals prior day closing stock.
                    opening = stock
                    # Simulate periodic integer replenishment; no receipts on the first day.
                    received = round(rate*cycle*supply) if i > 0 and i%cycle == 0 else 0
                    # Apply a periodic promotion discount and demand uplift.
                    promo = i%31 in (10,11,12)
                    actual_price = round(price*(0.85 if promo else 1),2)
                    # Add a weekend multiplier, gradual trend and random demand variation.
                    weekend = 1.2 if day.weekday()>=5 else 1
                    trend = 1 + i/250
                    # Generate potential demand (nonnegative integer), not necessarily sellable quantity.
                    potential = max(0,round(rng.gauss(rate*weekend*trend*(1.5 if promo else 1), max(1,rate*0.35))))
                    # Constrain shipments by stock on hand, then simulate same-day returns.
                    shipped = min(opening+received,potential)
                    returned = sum(rng.random()<0.09 for _ in range(shipped))
                    # Balance inventory using receipts, shipments and returned sellable units.
                    stock = opening+received-shipped+returned
                    # Persist the day × SKU fact with price and outbound/return logistics fees.
                    facts.append((day.isoformat(),sku,opening,received,shipped,returned,stock,actual_price,85.0,55.0))
    # Load the staged database transactionally: create schema, then dimension, then facts and mart.
    with sqlite3.connect(tmp) as conn:
        conn.executescript((ROOT/"sql/schema.sql").read_text(encoding="utf-8"))
        # Insert unique master records before their foreign-key-dependent facts.
        conn.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?)",products)
        # Bulk insert the entire fixture preserving one row per (day, SKU).
        conn.executemany("INSERT INTO daily_facts VALUES (?,?,?,?,?,?,?,?,?,?)",facts)
        # Define the reusable SQL view only after its source tables exist.
        conn.executescript((ROOT/"sql/mart.sql").read_text(encoding="utf-8"))
        # Optionally emit UTF-8 BOM CSV snapshots with headers for Excel/pandas review.
        if export_csv:
            for table in ("products","daily_facts"):
                cursor=conn.execute(f"SELECT * FROM {table} ORDER BY 1,2")
                with (db_path.parent/f"{table}.csv").open("w",newline="",encoding="utf-8-sig") as file:
                    writer=csv.writer(file)
                    writer.writerow([col[0] for col in cursor.description])
                    writer.writerows(cursor)
    # Publish the successfully committed database via atomic same-filesystem replacement.
    tmp.replace(db_path)
    # Return observed master and fact counts for regression tests.
    return len(products),len(facts)

# CLI: accept a seed and optional CSV export, then print the generated row counts.
if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--csv",action="store_true")
    args=parser.parse_args()
    print("Generated:",generate(seed=args.seed,export_csv=args.csv), "products, daily facts")
