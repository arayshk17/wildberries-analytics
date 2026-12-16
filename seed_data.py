"""Generate reproducible fictional SKU and daily inventory/sales data."""
import argparse
import csv
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "analytics.sqlite"
START = date(2026, 9, 1)
DAYS = 91

def generate(db_path=DB, seed=42, export_csv=False):
    rng = random.Random(seed)
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # Build into a temporary database and replace only after a successful commit.
    tmp = db_path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    specs = [
        ("TS", "Футболка Basic", "Футболки", 480, 1390, 9, 12),
        ("HD", "Худи Urban", "Худи", 1200, 2990, 6, 18),
        ("JN", "Джинсы Straight", "Джинсы", 1450, 3290, 5, 21),
        ("SW", "Свитшот Soft", "Свитшоты", 950, 2390, 7, 15),
        ("TR", "Брюки Relax", "Брюки", 1050, 2690, 4, 20),
        ("LS", "Лонгслив Everyday", "Лонгсливы", 620, 1690, 8, 14),
    ]
    products, facts = [], []
    for prefix, name, category, cost, price, demand, lead in specs:
        for size in ("S","M","L"):
            for color in ("чёрный","бежевый"):
                sku = f"{prefix}-{size}-{('BL' if color=='чёрный' else 'BE')}"
                products.append((sku,name,category,size,color,cost,price,0.19,lead))
                rate = demand * (1.25 if size=="M" else 0.85) * (1.15 if color=="чёрный" else 0.8)
                # Simulated imperfect replenishment yields healthy, slow and stockout SKUs.
                stock = rng.randint(35, 180)
                cycle = rng.choice([10,14,21,28])
                supply = rng.uniform(0.55,1.45)
                for i in range(DAYS):
                    day = START + timedelta(days=i)
                    opening = stock
                    received = round(rate*cycle*supply) if i > 0 and i%cycle == 0 else 0
                    promo = i%31 in (10,11,12)
                    actual_price = round(price*(0.85 if promo else 1),2)
                    weekend = 1.2 if day.weekday()>=5 else 1
                    trend = 1 + i/250
                    potential = max(0,round(rng.gauss(rate*weekend*trend*(1.5 if promo else 1), max(1,rate*0.35))))
                    shipped = min(opening+received,potential)
                    returned = sum(rng.random()<0.09 for _ in range(shipped))
                    stock = opening+received-shipped+returned
                    facts.append((day.isoformat(),sku,opening,received,shipped,returned,stock,actual_price,85.0,55.0))
    with sqlite3.connect(tmp) as conn:
        conn.executescript((ROOT/"sql/schema.sql").read_text(encoding="utf-8"))
        conn.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?)",products)
        conn.executemany("INSERT INTO daily_facts VALUES (?,?,?,?,?,?,?,?,?,?)",facts)
        conn.executescript((ROOT/"sql/mart.sql").read_text(encoding="utf-8"))
        if export_csv:
            for table in ("products","daily_facts"):
                cursor=conn.execute(f"SELECT * FROM {table} ORDER BY 1,2")
                with (db_path.parent/f"{table}.csv").open("w",newline="",encoding="utf-8-sig") as file:
                    writer=csv.writer(file)
                    writer.writerow([col[0] for col in cursor.description])
                    writer.writerows(cursor)
    tmp.replace(db_path)
    return len(products),len(facts)

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--csv",action="store_true")
    args=parser.parse_args()
    print("Generated:",generate(seed=args.seed,export_csv=args.csv), "products, daily facts")
