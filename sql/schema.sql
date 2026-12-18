-- Enforce product references when loading data.
PRAGMA foreign_keys = ON;
-- Product dimension: one row per SKU variant with financial and supply attributes.
CREATE TABLE products (
 sku TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
 size TEXT NOT NULL, color TEXT NOT NULL,
 -- Require positive prices/cost, valid commission fraction and lead time.
 unit_cost REAL NOT NULL CHECK(unit_cost > 0),
 base_price REAL NOT NULL CHECK(base_price > 0),
 commission_rate REAL NOT NULL CHECK(commission_rate BETWEEN 0 AND 1),
 lead_time_days INTEGER NOT NULL CHECK(lead_time_days > 0)
);
-- Daily fact grain: one calendar day × one SKU; SKU references products.
CREATE TABLE daily_facts (
 day TEXT NOT NULL, sku TEXT NOT NULL REFERENCES products(sku),
 -- Inventory measures and logistics costs must obey nonnegative value constraints.
 opening_stock INTEGER NOT NULL CHECK(opening_stock >= 0),
 received INTEGER NOT NULL CHECK(received >= 0),
 shipped INTEGER NOT NULL CHECK(shipped >= 0),
 returned INTEGER NOT NULL CHECK(returned BETWEEN 0 AND shipped),
 closing_stock INTEGER NOT NULL CHECK(closing_stock >= 0),
 sell_price REAL NOT NULL CHECK(sell_price > 0),
 outbound_fee REAL NOT NULL CHECK(outbound_fee >= 0),
 return_fee REAL NOT NULL CHECK(return_fee >= 0),
 -- Composite PK prevents fact multiplication and duplicate SKU-days.
 PRIMARY KEY(day, sku),
 -- Shipments cannot exceed available stock; reconcile inventory balance within each day.
 CHECK(shipped <= opening_stock + received),
 CHECK(closing_stock = opening_stock + received - shipped + returned)
);
-- Index SKU and day for filtered date-range and product-history retrieval.
CREATE INDEX idx_facts_sku_day ON daily_facts(sku, day);
