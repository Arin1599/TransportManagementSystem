
PRAGMA foreign_keys=ON;

BEGIN;

-- =====================================================================
-- Schema version table
-- =====================================================================
CREATE TABLE IF NOT EXISTS schema_version (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version TEXT NOT NULL UNIQUE,
    applied_at TEXT NOT NULL
);

-- Record this init schema version (idempotent) with IST timestamp
INSERT OR IGNORE INTO schema_version(version, applied_at)
VALUES ('001_init_rupees_materials_ts_ist', strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'));

-- =====================================================================
-- Reference: material master
-- =====================================================================
CREATE TABLE IF NOT EXISTS material (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    hazmat_code TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- =====================================================================
-- Fleet: truck
-- =====================================================================
CREATE TABLE IF NOT EXISTS truck (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plate_number TEXT NOT NULL UNIQUE,
    vin_or_chassis_no TEXT UNIQUE,
    make TEXT,
    model TEXT,
    year INTEGER CHECK(year >= 1900 AND year <= 2100),
    capacity_weight_kg INTEGER CHECK(capacity_weight_kg >= 0),
    fuel_type TEXT CHECK (fuel_type IN ('DIESEL','PETROL','CNG','ELECTRIC')),
    status TEXT NOT NULL CHECK (status IN ('ACTIVE','INACTIVE','MAINTENANCE','SOLD')) DEFAULT 'ACTIVE',
    purchase_date TEXT,
    purchase_price_rupees REAL CHECK(purchase_price_rupees >= 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    is_deleted INTEGER NOT NULL DEFAULT 0 CHECK(is_deleted IN (0,1))
);

-- =====================================================================
-- People: driver
-- =====================================================================
CREATE TABLE IF NOT EXISTS driver (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    phone TEXT,
    license_number TEXT UNIQUE,
    license_class TEXT,
    license_expiry_date TEXT,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE','INACTIVE','SUSPENDED')) DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    is_deleted INTEGER NOT NULL DEFAULT 0 CHECK(is_deleted IN (0,1))
);

-- =====================================================================
-- Reference: location
-- =====================================================================
CREATE TABLE IF NOT EXISTS location (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    address_line1 TEXT,
    city TEXT,
    state TEXT,
    pincode TEXT,
    latitude REAL,
    longitude REAL,
    type TEXT CHECK (type IN ('YARD','PLANT','PORT','WAREHOUSE','CLIENT_SITE')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- =====================================================================
-- Operations: trip (single origin/destination)
-- =====================================================================
CREATE TABLE IF NOT EXISTS trip (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    truck_id INTEGER NOT NULL,
    driver_id INTEGER NOT NULL,
    origin_location_id INTEGER NOT NULL,
    destination_location_id INTEGER NOT NULL,
    planned_start_ts TEXT,
    planned_end_ts TEXT,
    actual_start_ts TEXT,
    actual_end_ts TEXT,
    status TEXT NOT NULL CHECK (status IN ('PLANNED','IN_PROGRESS','COMPLETED','CANCELLED')) DEFAULT 'PLANNED',
    distance_km INTEGER CHECK (distance_km >= 0),
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(truck_id) REFERENCES truck(id) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY(driver_id) REFERENCES driver(id) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY(origin_location_id) REFERENCES location(id) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY(destination_location_id) REFERENCES location(id) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- =====================================================================
-- Operations: consignment (cargo per trip) — uses material_id
-- =====================================================================
CREATE TABLE IF NOT EXISTS consignment (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id INTEGER NOT NULL,
    material_id TEXT NOT NULL,
    description TEXT,
    weight_kg INTEGER CHECK (weight_kg >= 0),
    volume_m3 INTEGER CHECK (volume_m3 >= 0),
    height_ft REAL CHECK (height_ft >= 0),

    -- Sale rates in rupees
    rate_per_kg_rupees REAL CHECK (rate_per_kg_rupees >= 0),
    rate_per_m3_rupees REAL CHECK (rate_per_m3_rupees >= 0),
    rate_per_ft_rupees REAL CHECK (rate_per_ft_rupees >= 0),

    -- Purchase rates in rupees
    purchase_rate_per_kg_rupees REAL CHECK (purchase_rate_per_kg_rupees >= 0),
    purchase_rate_per_m3_rupees REAL CHECK (purchase_rate_per_m3_rupees >= 0),
    purchase_rate_per_ft_rupees REAL CHECK (purchase_rate_per_ft_rupees >= 0),

    -- Auto totals (stored generated columns)
    sale_total_rupees REAL GENERATED ALWAYS AS (
        COALESCE(weight_kg,0) * COALESCE(rate_per_kg_rupees,0) +
        COALESCE(volume_m3,0) * COALESCE(rate_per_m3_rupees,0) +
        COALESCE(height_ft,0) * COALESCE(rate_per_ft_rupees,0)
    ) STORED,
    purchase_total_rupees REAL GENERATED ALWAYS AS (
        COALESCE(weight_kg,0) * COALESCE(purchase_rate_per_kg_rupees,0) +
        COALESCE(volume_m3,0) * COALESCE(purchase_rate_per_m3_rupees,0) +
        COALESCE(height_ft,0) * COALESCE(purchase_rate_per_ft_rupees,0)
    ) STORED,

    status TEXT NOT NULL CHECK (status IN ('PLANNED','IN_TRANSIT','DELIVERED','CANCELLED')) DEFAULT 'PLANNED',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,

    FOREIGN KEY(trip_id) REFERENCES trip(id) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY(material_id) REFERENCES material(material_id) ON DELETE RESTRICT ON UPDATE CASCADE,

    UNIQUE(trip_id, material_id)
);

-- =====================================================================
-- Finance: emi_schedule (rupees)
-- =====================================================================
CREATE TABLE IF NOT EXISTS emi_schedule (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    truck_id INTEGER NOT NULL,
    lender_name TEXT,
    loan_account_no TEXT,
    principal_rupees REAL CHECK (principal_rupees >= 0),
    interest_rate_annual_pct REAL CHECK (interest_rate_annual_pct >= 0),
    start_date TEXT,
    end_date TEXT,
    installment_day_of_month INTEGER CHECK (installment_day_of_month >= 1 AND installment_day_of_month <= 31),
    status TEXT NOT NULL CHECK (status IN ('ACTIVE','CLOSED','DEFAULTED')) DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(truck_id) REFERENCES truck(id) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- =====================================================================
-- Finance: emi_payment (rupees)
-- =====================================================================
CREATE TABLE IF NOT EXISTS emi_payment (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    emi_schedule_id INTEGER NOT NULL,
    due_date TEXT,
    amount_due_rupees REAL CHECK (amount_due_rupees >= 0),
    amount_paid_rupees REAL CHECK (amount_paid_rupees >= 0),
    paid_date TEXT,
    payment_mode TEXT CHECK (payment_mode IN ('NEFT','IMPS','CASH','CHEQUE','UPI')),
    receipt_no TEXT,
    note TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(emi_schedule_id) REFERENCES emi_schedule(id) ON DELETE CASCADE ON UPDATE CASCADE
);

-- =====================================================================
-- Maintenance: work_order (rupees total maintained by triggers)
-- =====================================================================
CREATE TABLE IF NOT EXISTS work_order (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    truck_id INTEGER NOT NULL,
    opened_ts TEXT NOT NULL,
    closed_ts TEXT,
    status TEXT NOT NULL CHECK (status IN ('OPEN','IN_PROGRESS','CLOSED','CANCELLED')) DEFAULT 'OPEN',
    odometer_km INTEGER CHECK (odometer_km >= 0),
    description TEXT,
    vendor_name TEXT,
    total_rupees REAL CHECK (total_rupees >= 0) DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(truck_id) REFERENCES truck(id) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- =====================================================================
-- Maintenance: work_order_item (line_total as generated)
-- =====================================================================
CREATE TABLE IF NOT EXISTS work_order_item (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    work_order_id INTEGER NOT NULL,
    description TEXT NOT NULL,
    line_type TEXT NOT NULL CHECK (line_type IN ('PART','LABOR','FLUID','OTHER')),
    qty REAL CHECK (qty >= 0),
    uom TEXT CHECK (uom IN ('PCS','LITER','KG','HOUR')),
    rate_rupees REAL CHECK (rate_rupees >= 0),
    line_total_rupees REAL GENERATED ALWAYS AS (
        COALESCE(qty,0) * COALESCE(rate_rupees,0)
    ) STORED,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(work_order_id) REFERENCES work_order(id) ON DELETE CASCADE ON UPDATE CASCADE
);

-- =====================================================================
-- Users: authentication and roles
-- =====================================================================
CREATE TABLE IF NOT EXISTS user (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('ADMIN','USER')) DEFAULT 'USER',
  is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- =====================================================================
-- Triggers: IST timestamps (DD-MM-YYYY HH24:Mi:ss) for all tables
-- Column-scoped UPDATE triggers avoid recursion.
-- =====================================================================

-- material
CREATE TRIGGER IF NOT EXISTS trg_material_ai_ts
AFTER INSERT ON material
BEGIN
    UPDATE material
    SET created_at = COALESCE(created_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')),
        updated_at = COALESCE(updated_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'))
    WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_material_au_ts
AFTER UPDATE OF material_id, name, description, hazmat_code, is_active ON material
BEGIN
    UPDATE material
    SET updated_at = strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')
    WHERE id = NEW.id;
END;

-- truck
CREATE TRIGGER IF NOT EXISTS trg_truck_ai_ts
AFTER INSERT ON truck
BEGIN
    UPDATE truck
    SET created_at = COALESCE(created_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')),
        updated_at = COALESCE(updated_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'))
    WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_truck_au_ts
AFTER UPDATE OF plate_number, vin_or_chassis_no, make, model, year, capacity_weight_kg, fuel_type, status, purchase_date, purchase_price_rupees, is_deleted ON truck
BEGIN
    UPDATE truck
    SET updated_at = strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')
    WHERE id = NEW.id;
END;

-- driver
CREATE TRIGGER IF NOT EXISTS trg_driver_ai_ts
AFTER INSERT ON driver
BEGIN
    UPDATE driver
    SET created_at = COALESCE(created_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')),
        updated_at = COALESCE(updated_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'))
    WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_driver_au_ts
AFTER UPDATE OF full_name, phone, license_number, license_class, license_expiry_date, status, is_deleted ON driver
BEGIN
    UPDATE driver
    SET updated_at = strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')
    WHERE id = NEW.id;
END;

-- location
CREATE TRIGGER IF NOT EXISTS trg_location_ai_ts
AFTER INSERT ON location
BEGIN
    UPDATE location
    SET created_at = COALESCE(created_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')),
        updated_at = COALESCE(updated_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'))
    WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_location_au_ts
AFTER UPDATE OF name, address_line1, city, state, pincode, latitude, longitude, type ON location
BEGIN
    UPDATE location
    SET updated_at = strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')
    WHERE id = NEW.id;
END;

-- trip
CREATE TRIGGER IF NOT EXISTS trg_trip_ai_ts
AFTER INSERT ON trip
BEGIN
    UPDATE trip
    SET created_at = COALESCE(created_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')),
        updated_at = COALESCE(updated_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'))
    WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_trip_au_ts
AFTER UPDATE OF truck_id, driver_id, origin_location_id, destination_location_id, planned_start_ts, planned_end_ts, actual_start_ts, actual_end_ts, status, distance_km, notes ON trip
BEGIN
    UPDATE trip
    SET updated_at = strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')
    WHERE id = NEW.id;
END;

-- consignment
CREATE TRIGGER IF NOT EXISTS trg_consignment_ai_ts
AFTER INSERT ON consignment
BEGIN
    UPDATE consignment
    SET created_at = COALESCE(created_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')),
        updated_at = COALESCE(updated_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'))
    WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_consignment_au_ts
AFTER UPDATE OF trip_id, material_id, description, weight_kg, volume_m3, height_ft, rate_per_kg_rupees, rate_per_m3_rupees, rate_per_ft_rupees, purchase_rate_per_kg_rupees, purchase_rate_per_m3_rupees, purchase_rate_per_ft_rupees, status ON consignment
BEGIN
    UPDATE consignment
    SET updated_at = strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')
    WHERE id = NEW.id;
END;

-- emi_schedule
CREATE TRIGGER IF NOT EXISTS trg_emi_schedule_ai_ts
AFTER INSERT ON emi_schedule
BEGIN
    UPDATE emi_schedule
    SET created_at = COALESCE(created_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')),
        updated_at = COALESCE(updated_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'))
    WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_emi_schedule_au_ts
AFTER UPDATE OF truck_id, lender_name, loan_account_no, principal_rupees, interest_rate_annual_pct, start_date, end_date, installment_day_of_month, status ON emi_schedule
BEGIN
    UPDATE emi_schedule
    SET updated_at = strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')
    WHERE id = NEW.id;
END;

-- emi_payment
CREATE TRIGGER IF NOT EXISTS trg_emi_payment_ai_ts
AFTER INSERT ON emi_payment
BEGIN
    UPDATE emi_payment
    SET created_at = COALESCE(created_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')),
        updated_at = COALESCE(updated_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'))
    WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_emi_payment_au_ts
AFTER UPDATE OF emi_schedule_id, due_date, amount_due_rupees, amount_paid_rupees, paid_date, payment_mode, receipt_no, note ON emi_payment
BEGIN
    UPDATE emi_payment
    SET updated_at = strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')
    WHERE id = NEW.id;
END;

-- work_order
CREATE TRIGGER IF NOT EXISTS trg_work_order_ai_ts
AFTER INSERT ON work_order
BEGIN
    UPDATE work_order
    SET created_at = COALESCE(created_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')),
        updated_at = COALESCE(updated_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'))
    WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_work_order_au_ts
AFTER UPDATE OF truck_id, opened_ts, closed_ts, status, odometer_km, description, vendor_name ON work_order
BEGIN
    UPDATE work_order
    SET updated_at = strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')
    WHERE id = NEW.id;
END;

-- work_order_item
CREATE TRIGGER IF NOT EXISTS trg_work_order_item_ai_ts
AFTER INSERT ON work_order_item
BEGIN
    UPDATE work_order_item
    SET created_at = COALESCE(created_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')),
        updated_at = COALESCE(updated_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'))
    WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_work_order_item_au_ts
AFTER UPDATE OF work_order_id, description, line_type, qty, uom, rate_rupees ON work_order_item
BEGIN
    UPDATE work_order_item
    SET updated_at = strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')
    WHERE id = NEW.id;
END;

-- user
CREATE TRIGGER IF NOT EXISTS trg_user_ai_ts
AFTER INSERT ON user
BEGIN
    UPDATE user
    SET created_at = COALESCE(created_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')),
        updated_at = COALESCE(updated_at, strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes'))
    WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_user_au_ts
AFTER UPDATE OF username, password_hash, role, is_active ON user
BEGIN
    UPDATE user
    SET updated_at = strftime('%d-%m-%Y %H:%M:%S','now','+5 hours','+30 minutes')
    WHERE id = NEW.id;
END;

-- =====================================================================
-- Work Order total triggers (sum of items) - avoid firing on timestamp-only updates
-- =====================================================================
CREATE TRIGGER IF NOT EXISTS trg_work_order_item_ai
AFTER INSERT ON work_order_item
BEGIN
    UPDATE work_order
    SET total_rupees = (
        SELECT COALESCE(SUM(line_total_rupees),0)
        FROM work_order_item
        WHERE work_order_id = NEW.work_order_id
    )
    WHERE id = NEW.work_order_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_work_order_item_au
AFTER UPDATE OF work_order_id, description, line_type, qty, uom, rate_rupees ON work_order_item
BEGIN
    UPDATE work_order
    SET total_rupees = (
        SELECT COALESCE(SUM(line_total_rupees),0)
        FROM work_order_item
        WHERE work_order_id = NEW.work_order_id
    )
    WHERE id = NEW.work_order_id;
    UPDATE work_order
    SET total_rupees = (
        SELECT COALESCE(SUM(line_total_rupees),0)
        FROM work_order_item
        WHERE work_order_id = OLD.work_order_id
    )
    WHERE id = OLD.work_order_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_work_order_item_ad
AFTER DELETE ON work_order_item
BEGIN
    UPDATE work_order
    SET total_rupees = (
        SELECT COALESCE(SUM(line_total_rupees),0)
        FROM work_order_item
        WHERE work_order_id = OLD.work_order_id
    )
    WHERE id = OLD.work_order_id;
END;

-- =====================================================================
-- Indexes for performance
-- =====================================================================
CREATE INDEX IF NOT EXISTS idx_trip_truck ON trip(truck_id);
CREATE INDEX IF NOT EXISTS idx_trip_driver ON trip(driver_id);
CREATE INDEX IF NOT EXISTS idx_trip_status ON trip(status);
CREATE INDEX IF NOT EXISTS idx_trip_planned_start ON trip(planned_start_ts);

CREATE INDEX IF NOT EXISTS idx_consignment_trip ON consignment(trip_id);
CREATE INDEX IF NOT EXISTS idx_consignment_status ON consignment(status);
CREATE INDEX IF NOT EXISTS idx_consignment_material ON consignment(material_id);

CREATE INDEX IF NOT EXISTS idx_work_order_truck ON work_order(truck_id);
CREATE INDEX IF NOT EXISTS idx_work_order_status ON work_order(status);

CREATE INDEX IF NOT EXISTS idx_emi_payment_schedule_due ON emi_payment(emi_schedule_id, due_date);

-- Optional: indexes on generated totals if used in filtering/sorting
-- CREATE INDEX IF NOT EXISTS idx_consignment_sale_total ON consignment(sale_total_rupees);
-- CREATE INDEX IF NOT EXISTS idx_consignment_purchase_total ON consignment(purchase_total_rupees);
-- CREATE INDEX IF NOT EXISTS idx_work_order_total ON work_order(total_rupees);

COMMIT;
