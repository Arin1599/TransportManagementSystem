
# app/app.py
from datetime import datetime
import sqlite3
from flask import Flask, request, jsonify,Response
import json
from pydantic import BaseModel, Field, ValidationError, field_validator

DB_PATH = "db/tms.db"

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn

# ---------- Pydantic DTOs ----------

class TruckCreate(BaseModel):
    plate_number: str = Field(min_length=4)
    vin_or_chassis_no: str | None = None
    make: str | None = None
    model: str | None = None
    year: int | None = Field(default=None, ge=1900, le=2100)
    capacity_weight_kg: int | None = Field(default=None, ge=0)
    fuel_type: str = Field(default="DIESEL")
    status: str = Field(default="ACTIVE")
    purchase_date: str | None = None   # ISO date "YYYY-MM-DD"
    purchase_price_paise: int | None = Field(default=None, ge=0)

    @field_validator("fuel_type")
    def valid_fuel(cls, v):
        allowed = {"DIESEL","PETROL","CNG","ELECTRIC"}
        if v not in allowed: raise ValueError(f"fuel_type must be one of {allowed}")
        return v

    @field_validator("status")
    def valid_status(cls, v):
        allowed = {"ACTIVE","INACTIVE","MAINTENANCE","SOLD"}
        if v not in allowed: raise ValueError(f"status must be one of {allowed}")
        return v

class DriverCreate(BaseModel):
    full_name: str
    phone: str | None = None
    license_number: str | None = None
    license_class: str | None = None
    license_expiry_date: str | None = None  # ISO date
    status: str = "ACTIVE"

    @field_validator("status")
    def valid_status(cls, v):
        allowed = {"ACTIVE","INACTIVE","SUSPENDED"}
        if v not in allowed: raise ValueError(f"status must be one of {allowed}")
        return v

class LocationCreate(BaseModel):
    name: str
    address_line1: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    type: str | None = None

    @field_validator("type")
    def valid_type(cls, v):
        if v is None: return v
        allowed = {"YARD","PLANT","PORT","WAREHOUSE","CLIENT_SITE"}
        if v not in allowed: raise ValueError(f"type must be one of {allowed}")
        return v

class TripCreate(BaseModel):
    truck_id: int
    driver_id: int
    origin_location_id: int
    destination_location_id: int
    planned_start_ts: str | None = None  # ISO datetime
    planned_end_ts: str | None = None
    notes: str | None = None


class ConsignmentCreate(BaseModel):
    reference_no: str
    description: str | None = None
    weight_kg: int = Field(ge=0)
    volume_m3: int | None = Field(default=None, ge=0)
    height_ft: float | None = Field(default=None, ge=0)
    rate_per_kg_paise: int | None = Field(default=None, ge=0)
    rate_per_m3_paise: int | None = Field(default=None, ge=0)
    rate_per_ft_paise: int | None = Field(default=None, ge=0)
    hazmat_code: str | None = None
    status: str = "PLANNED"

    @field_validator("status")
    def valid_status(cls, v):
        allowed = {"PLANNED","IN_TRANSIT","DELIVERED","CANCELLED"}
        if v not in allowed:
            raise ValueError(f"status must be one of {allowed}")
        return v


# ---------- Flask app ----------

app = Flask(__name__)

def now_iso():
    return datetime.utcnow().isoformat()

def handle_validation(model_cls):
    try:
        data = model_cls(**request.json)
        return data, None
    except ValidationError as e:
        return None, jsonify({"error": e.errors()}), 400

# Fleet
@app.post("/trucks")
def create_truck():
    data, err = handle_validation(TruckCreate)
    if err: return err
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO truck (
            plate_number, vin_or_chassis_no, make, model, year,
            capacity_weight_kg, fuel_type, status, purchase_date,
            purchase_price_paise, created_at, updated_at, is_deleted
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
    """, (
        data.plate_number, data.vin_or_chassis_no, data.make, data.model, data.year,
        data.capacity_weight_kg, data.fuel_type, data.status, data.purchase_date,
        data.purchase_price_paise, now_iso(), now_iso()
    ))
    conn.commit()
    truck_id = cur.lastrowid
    conn.close()
    return jsonify({"id": truck_id}), 201

@app.get("/trucks")
def list_trucks():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM truck WHERE is_deleted=0 ORDER BY id DESC")
    rows = [dict(row) for row in cur.fetchall()]
    conn.close()
    return jsonify(rows)

# People
@app.post("/drivers")
def create_driver():
    data, err = handle_validation(DriverCreate)
    if err: return err
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO driver (
            full_name, phone, license_number, license_class,
            license_expiry_date, status, created_at, updated_at, is_deleted
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
    """, (
        data.full_name, data.phone, data.license_number, data.license_class,
        data.license_expiry_date, data.status, now_iso(), now_iso()
    ))
    conn.commit()
    driver_id = cur.lastrowid
    conn.close()
    return jsonify({"id": driver_id}), 201

# Reference
@app.post("/locations")
def create_location():
    data, err = handle_validation(LocationCreate)
    if err: return err
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO location (
            name, address_line1, city, state, pincode,
            latitude, longitude, type, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        data.name, data.address_line1, data.city, data.state, data.pincode,
        data.latitude, data.longitude, data.type, now_iso(), now_iso()
    ))
    conn.commit()
    loc_id = cur.lastrowid
    conn.close()
    return jsonify({"id": loc_id}), 201

# Operations
@app.post("/trips")
def create_trip():
    data, err = handle_validation(TripCreate)
    if err: return err
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO trip (
            truck_id, driver_id, origin_location_id, destination_location_id,
            planned_start_ts, planned_end_ts, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'PLANNED', ?, ?)
    """, (
        data.truck_id, data.driver_id, data.origin_location_id, data.destination_location_id,
        data.planned_start_ts, data.planned_end_ts, now_iso(), now_iso()
    ))
    conn.commit()
    trip_id = cur.lastrowid
    conn.close()
    return jsonify({"id": trip_id}), 201


@app.post("/trips/<int:trip_id>/consignments")
def add_consignment(trip_id: int):
    data, err = handle_validation(ConsignmentCreate)
    if err: return err
    conn = get_conn()
    cur = conn.cursor()
    # Ensure trip exists
    cur.execute("SELECT id FROM trip WHERE id=?", (trip_id,))
    if cur.fetchone() is None:
        conn.close()
        return jsonify({"error": "Trip not found"}), 404

    cur.execute("""
        INSERT INTO consignment (
            trip_id, reference_no, description, weight_kg, volume_m3, height_ft,
            rate_per_kg_paise, rate_per_m3_paise, rate_per_ft_paise,
            hazmat_code, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        trip_id, data.reference_no, data.description, data.weight_kg, data.volume_m3, data.height_ft,
        data.rate_per_kg_paise, data.rate_per_m3_paise, data.rate_per_ft_paise,
        data.hazmat_code, data.status, now_iso(), now_iso()
    ))
    conn.commit()
    cons_id = cur.lastrowid
    conn.close()
    return jsonify({"id": cons_id}), 201

@app.get("/trips/<int:trip_id>")
def get_trip(trip_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM trip WHERE id=?", (trip_id,))
    trip = cur.fetchone()
    if trip is None:
        conn.close()
        return jsonify({"error": "Trip not found"}), 404
    cur.execute("SELECT * FROM consignment WHERE trip_id=?", (trip_id,))
    consignments = [dict(row) for row in cur.fetchall()]
    conn.close()
    return jsonify({"trip": dict(trip), "consignments": consignments})



if __name__ == "__main__":
    app.run(debug=True)
