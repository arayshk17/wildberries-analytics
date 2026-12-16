PRAGMA foreign_keys = ON;
CREATE TABLE products (
 sku TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
 size TEXT NOT NULL, color TEXT NOT NULL,
 unit_cost REAL NOT NULL CHECK(unit_cost > 0),
 base_price REAL NOT NULL CHECK(base_price > 0),
 commission_rate REAL NOT NULL CHECK(commission_rate BETWEEN 0 AND 1),
 lead_time_days INTEGER NOT NULL CHECK(lead_time_days > 0)
);
CREATE TABLE daily_facts (
 day TEXT NOT NULL, sku TEXT NOT NULL REFERENCES products(sku),
 opening_stock INTEGER NOT NULL CHECK(opening_stock >= 0),
 received INTEGER NOT NULL CHECK(received >= 0),
 shipped INTEGER NOT NULL CHECK(shipped >= 0),
 returned INTEGER NOT NULL CHECK(returned BETWEEN 0 AND shipped),
 closing_stock INTEGER NOT NULL CHECK(closing_stock >= 0),
 sell_price REAL NOT NULL CHECK(sell_price > 0),
 outbound_fee REAL NOT NULL CHECK(outbound_fee >= 0),
 return_fee REAL NOT NULL CHECK(return_fee >= 0),
 PRIMARY KEY(day, sku),
 CHECK(shipped <= opening_stock + received),
 CHECK(closing_stock = opening_stock + received - shipped + returned)
);
CREATE INDEX idx_facts_sku_day ON daily_facts(sku, day);
