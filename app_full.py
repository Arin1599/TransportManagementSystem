
#!/usr/bin/env python3
from flask import Flask, request, jsonify, render_template, session, redirect, url_for
import sqlite3
from werkzeug.security import check_password_hash, generate_password_hash
from functools import wraps
from datetime import datetime, timezone, timedelta

app = Flask(__name__, template_folder='templates', static_folder='static', static_url_path='/static')
app.secret_key = 'change-me-secret'  # set from env/secret manager

DB_PATH = 'db/tms.db'

# ---------------------------------------------------------------------
# Time helpers (IST, DD-MM-YYYY HH:MM:SS)
# ---------------------------------------------------------------------
IST = timezone(timedelta(hours=5, minutes=30))

def now_ist_str():
    return datetime.now(IST).strftime('%d-%m-%Y %H:%M:%S')

# ---------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON;')
    conn.execute('PRAGMA journal_mode=WAL;')
    return conn

# ---------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------
@app.get('/login')
def login_page():
    return render_template('login.html', title='Login')

@app.post('/auth/login')
def login_post():
    data = request.get_json(silent=True) or {}
    username = data.get('username'); password = data.get('password')
    if not username or not password:
        return jsonify({'error': 'Missing username or password'}), 400
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM user WHERE username=? AND is_active=1', (username,))
    row = cur.fetchone(); conn.close()
    if not row or not check_password_hash(row['password_hash'], password):
        return jsonify({'error': 'Invalid credentials'}), 401
    session['user'] = {'id': row['id'], 'username': row['username'], 'role': row['role']}
    return jsonify({'ok': True})

@app.post('/auth/logout')
def logout_post():
    session.pop('user', None)
    return redirect(url_for('login_page'))

def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login_page'))
        return view(*args, **kwargs)
    return wrapper

def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        u = session.get('user')
        if not u or u.get('role') != 'ADMIN':
            return jsonify({'error': 'Admin required'}), 403
        return view(*args, **kwargs)
    return wrapper

@app.before_request
def protect_admin_paths():
    if request.path.startswith('/admin') and 'user' not in session:
        return redirect(url_for('login_page'))

# ---------------------------------------------------------------------
# Page Views
# ---------------------------------------------------------------------
@app.get('/admin')
@login_required
def admin_dashboard():
    return render_template('dashboard.html', title='Admin Dashboard')

@app.get('/admin/trucks')
@login_required
def admin_trucks():
    return render_template('trucks.html', title='Trucks')

@app.get('/admin/drivers')
@login_required
def admin_drivers():
    return render_template('drivers.html', title='Drivers')

@app.get('/admin/locations')
@login_required
def admin_locations():
    return render_template('locations.html', title='Locations')

@app.get('/admin/trips')
@login_required
def admin_trips():
    return render_template('trips.html', title='Trips')

@app.get('/admin/materials')
@login_required
def admin_materials():
    return render_template('materials.html', title='Materials')

@app.get('/admin/users')
@login_required
def admin_users_page():
    return render_template('users.html', title='Users')

# ---------------------------------------------------------------------
# Admin APIs
# ---------------------------------------------------------------------
# Users
@app.get('/admin/api/users')
@login_required
@admin_required
def users_list():
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT id, username, role, is_active FROM user ORDER BY id DESC')
    rows = [dict(r) for r in cur.fetchall()]
    conn.close(); return jsonify(rows)

@app.post('/admin/api/users')
@login_required
@admin_required
def users_create():
    data = request.get_json(silent=True) or {}
    username = data.get('username'); password = data.get('password'); role = data.get('role', 'USER')
    if not username or not password:
        return jsonify({'error': 'username and password required'}), 400
    if role not in ('ADMIN', 'USER'):
        return jsonify({'error': 'invalid role'}), 400
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute(
            'INSERT INTO user (username, password_hash, role, is_active, created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?)',
            (username, generate_password_hash(password), role, now_ist_str(), now_ist_str())
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close(); return jsonify({'error': 'username exists'}), 409
    uid = cur.lastrowid; conn.close(); return jsonify({'id': uid}), 201

@app.patch('/admin/api/users/<int:user_id>')
@login_required
@admin_required
def users_update(user_id: int):
    data = request.get_json(silent=True) or {}
    toggle = data.get('toggle_active')
    conn = get_conn(); cur = conn.cursor()
    if toggle:
        cur.execute('SELECT is_active FROM user WHERE id=?', (user_id,))
        row = cur.fetchone()
        if not row:
            conn.close(); return jsonify({'error': 'not found'}), 404
        new_val = 0 if row['is_active'] == 1 else 1
        cur.execute('UPDATE user SET is_active=? WHERE id=?', (new_val, user_id))
        conn.commit(); conn.close(); return jsonify({'id': user_id, 'is_active': new_val})
    conn.close(); return jsonify({'error': 'nothing to update'}), 400

@app.delete('/admin/api/users/<int:user_id>')
@login_required
@admin_required
def users_delete(user_id: int):
    conn = get_conn(); cur = conn.cursor()
    cur.execute('DELETE FROM user WHERE id=?', (user_id,))
    conn.commit(); conn.close(); return ('', 204)

# Trucks
@app.get('/admin/api/trucks')
@login_required
def trucks_list():
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM truck WHERE is_deleted=0 ORDER BY id DESC')
    rows = [dict(r) for r in cur.fetchall()]
    conn.close(); return jsonify(rows)

@app.post('/admin/api/trucks')
@login_required
@admin_required
def trucks_create():
    d = request.get_json(silent=True) or {}
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute('''
            INSERT INTO truck (
                plate_number, vin_or_chassis_no, make, model, year, capacity_weight_kg,
                fuel_type, status, purchase_date, purchase_price_rupees,
                created_at, updated_at, is_deleted
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        ''', (
            d.get('plate_number'), d.get('vin_or_chassis_no'), d.get('make'), d.get('model'),
            d.get('year'), d.get('capacity_weight_kg'), d.get('fuel_type', 'DIESEL'),
            d.get('status', 'ACTIVE'), d.get('purchase_date'), d.get('purchase_price_rupees'),
            now_ist_str(), now_ist_str()
        ))
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.close(); return jsonify({'error': str(e)}), 400
    tid = cur.lastrowid; conn.close(); return jsonify({'id': tid}), 201

@app.patch('/admin/api/trucks/<int:truck_id>')
@login_required
@admin_required
def trucks_update(truck_id: int):
    d = request.get_json(silent=True) or {}
    sets, vals = [], []
    for k in ['plate_number','vin_or_chassis_no','make','model','year','capacity_weight_kg','fuel_type','status','purchase_date','purchase_price_rupees']:
        if k in d and d[k] is not None:
            sets.append(f"{k}=?"); vals.append(d[k])
    if not sets: return jsonify({'error': 'no fields to update'}), 400
    vals += [truck_id]
    conn = get_conn(); cur = conn.cursor()
    cur.execute(f"UPDATE truck SET {', '.join(sets)} WHERE id=?", vals)
    conn.commit(); conn.close(); return jsonify({'id': truck_id})

@app.delete('/admin/api/trucks/<int:truck_id>')
@login_required
@admin_required
def trucks_delete(truck_id: int):
    conn = get_conn(); cur = conn.cursor()
    cur.execute('UPDATE truck SET is_deleted=1 WHERE id=?', (truck_id,))
    conn.commit(); conn.close(); return ('', 204)

# Drivers
@app.get('/admin/api/drivers')
@login_required
def drivers_list():
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM driver WHERE is_deleted=0 ORDER BY id DESC')
    rows = [dict(r) for r in cur.fetchall()]
    conn.close(); return jsonify(rows)

@app.post('/admin/api/drivers')
@login_required
@admin_required
def drivers_create():
    d = request.get_json(silent=True) or {}
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute('''
            INSERT INTO driver (
                full_name, phone, license_number, license_class, license_expiry_date,
                status, created_at, updated_at, is_deleted
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
        ''', (
            d.get('full_name'), d.get('phone'), d.get('license_number'), d.get('license_class'),
            d.get('license_expiry_date'), d.get('status', 'ACTIVE'),
            now_ist_str(), now_ist_str()
        ))
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.close(); return jsonify({'error': str(e)}), 400
    did = cur.lastrowid; conn.close(); return jsonify({'id': did}), 201

@app.patch('/admin/api/drivers/<int:driver_id>')
@login_required
@admin_required
def drivers_update(driver_id: int):
    d = request.get_json(silent=True) or {}
    sets, vals = [], []
    for k in ['full_name','phone','license_number','license_class','license_expiry_date','status']:
        if k in d and d[k] is not None:
            sets.append(f"{k}=?"); vals.append(d[k])
    if not sets: return jsonify({'error': 'no fields to update'}), 400
    vals += [driver_id]
    conn = get_conn(); cur = conn.cursor()
    cur.execute(f"UPDATE driver SET {', '.join(sets)} WHERE id=?", vals)
    conn.commit(); conn.close(); return jsonify({'id': driver_id})

@app.delete('/admin/api/drivers/<int:driver_id>')
@login_required
@admin_required
def drivers_delete(driver_id: int):
    conn = get_conn(); cur = conn.cursor()
    cur.execute('UPDATE driver SET is_deleted=1 WHERE id=?', (driver_id,))
    conn.commit(); conn.close(); return ('', 204)

# Locations
@app.get('/admin/api/locations')
@login_required
def locations_list():
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM location ORDER BY id DESC')
    rows = [dict(r) for r in cur.fetchall()]
    conn.close(); return jsonify(rows)

@app.post('/admin/api/locations')
@login_required
@admin_required
def locations_create():
    d = request.get_json(silent=True) or {}
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute('''
            INSERT INTO location (name, address_line1, city, state, pincode, latitude, longitude, type,
                                   created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            d.get('name'), d.get('address_line1'), d.get('city'), d.get('state'),
            d.get('pincode'), d.get('latitude'), d.get('longitude'), d.get('type'),
            now_ist_str(), now_ist_str()
        ))
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.close(); return jsonify({'error': str(e)}), 400
    lid = cur.lastrowid; conn.close(); return jsonify({'id': lid}), 201

@app.patch('/admin/api/locations/<int:loc_id>')
@login_required
@admin_required
def locations_update(loc_id: int):
    d = request.get_json(silent=True) or {}
    sets, vals = [], []
    for k in ['name','address_line1','city','state','pincode','latitude','longitude','type']:
        if k in d and d[k] is not None:
            sets.append(f"{k}=?"); vals.append(d[k])
    if not sets: return jsonify({'error': 'no fields to update'}), 400
    vals += [loc_id]
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute(f"UPDATE location SET {', '.join(sets)} WHERE id=?", vals)
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.close(); return jsonify({'error': str(e)}), 400
    conn.close(); return jsonify({'id': loc_id})

@app.delete('/admin/api/locations/<int:loc_id>')
@login_required
@admin_required
def locations_delete(loc_id: int):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute('DELETE FROM location WHERE id=?', (loc_id,))
        conn.commit()
    except sqlite3.IntegrityError as e:
        # likely due to FK restrict (trips referencing the location)
        conn.close(); return jsonify({'error': str(e)}), 400
    conn.close(); return ('', 204)

# Materials
@app.get('/admin/api/materials')
@login_required
def materials_list():
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT id, material_id, name, description, hazmat_code, is_active FROM material ORDER BY id DESC')
    rows = [dict(r) for r in cur.fetchall()]
    conn.close(); return jsonify(rows)

@app.post('/admin/api/materials')
@login_required
@admin_required
def materials_create():
    d = request.get_json(silent=True) or {}
    if not d.get('material_id') or not d.get('name'):
        return jsonify({'error': 'material_id and name required'}), 400
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute('''
            INSERT INTO material (material_id, name, description, hazmat_code, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, COALESCE(?, 1), ?, ?)
        ''', (d['material_id'], d['name'], d.get('description'), d.get('hazmat_code'), d.get('is_active'),
              now_ist_str(), now_ist_str()))
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.close(); return jsonify({'error': str(e)}), 400
    mid = cur.lastrowid; conn.close(); return jsonify({'id': mid}), 201

@app.patch('/admin/api/materials/<string:material_id>')
@login_required
@admin_required
def materials_update(material_id: str):
    d = request.get_json(silent=True) or {}
    sets, vals = [], []
    for k in ['name','description','hazmat_code','is_active']:
        if k in d and d[k] is not None:
            sets.append(f"{k}=?"); vals.append(d[k])
    if not sets: return jsonify({'error': 'no fields to update'}), 400
    vals += [material_id]
    conn = get_conn(); cur = conn.cursor()
    cur.execute(f"UPDATE material SET {', '.join(sets)} WHERE material_id=?", vals)
    if cur.rowcount == 0:
        conn.close(); return jsonify({'error': 'not found'}), 404
    conn.commit(); conn.close(); return jsonify({'material_id': material_id})

@app.delete('/admin/api/materials/<string:material_id>')
@login_required
@admin_required
def materials_delete(material_id: str):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute('DELETE FROM material WHERE material_id=?', (material_id,))
        conn.commit()
        if cur.rowcount == 0:
            conn.close(); return jsonify({'error': 'not found'}), 404
    except sqlite3.IntegrityError as e:
        conn.close(); return jsonify({'error': str(e)}), 400
    conn.close(); return ('', 204)

# Trips (+ consignments)
@app.get('/admin/api/trips')
@login_required
def trips_list():
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM trip ORDER BY id DESC')
    rows = [dict(r) for r in cur.fetchall()]
    conn.close(); return jsonify(rows)

@app.post('/admin/api/trips')
@login_required
# @admin_required
def trips_create():
    d = request.get_json(silent=True) or {}
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute('''
            INSERT INTO trip (
                truck_id, driver_id, origin_location_id, destination_location_id,
                planned_start_ts, planned_end_ts,
                distance_km,
                misc_expenses_rupees, driver_expense_rupees,
                status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'PLANNED', ?, ?)
        ''', (
            d.get('truck_id'), d.get('driver_id'),
            d.get('origin_location_id'), d.get('destination_location_id'),
            d.get('planned_start_ts'), d.get('planned_end_ts'),
            d.get('distance_km'),
            d.get('misc_expenses_rupees'), d.get('driver_expense_rupees'),
            now_ist_str(), now_ist_str()
        ))
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.close(); return jsonify({'error': str(e)}), 400
    tid = cur.lastrowid; conn.close(); return jsonify({'id': tid}), 201

@app.get('/admin/api/trips/<int:trip_id>')
@login_required
def trip_detail(trip_id: int):
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT * FROM trip WHERE id=?', (trip_id,))
    trip = cur.fetchone()
    if not trip:
        conn.close(); return jsonify({'error':'not found'}), 404
    cur.execute('SELECT * FROM consignment WHERE trip_id=? ORDER BY id DESC', (trip_id,))
    consignments = [dict(r) for r in cur.fetchall()]
    conn.close(); return jsonify({'trip': dict(trip), 'consignments': consignments})

@app.delete('/admin/api/trips/<int:trip_id>')
@login_required
@admin_required
def trip_delete(trip_id: int):
    conn = get_conn(); cur = conn.cursor()
    cur.execute('DELETE FROM trip WHERE id=?', (trip_id,))
    conn.commit(); conn.close(); return ('', 204)

@app.post('/admin/api/trips/<int:trip_id>/consignments')
@login_required
@admin_required
def consignment_add(trip_id: int):
    d = request.get_json(silent=True) or {}
    conn = get_conn(); cur = conn.cursor()
    # ensure trip exists
    cur.execute('SELECT id FROM trip WHERE id=?', (trip_id,))
    if cur.fetchone() is None:
        conn.close(); return jsonify({'error':'Trip not found'}), 404
    # ensure material exists
    material_id = d.get('material_id')
    if not material_id:
        conn.close(); return jsonify({'error':'material_id required'}), 400
    cur.execute('SELECT material_id FROM material WHERE material_id=? AND is_active=1', (material_id,))
    if cur.fetchone() is None:
        conn.close(); return jsonify({'error':'Material not found or inactive'}), 404
    try:
        cur.execute('''
            INSERT INTO consignment (
                trip_id, material_id, description, weight_kg, volume_m3, height_ft,
                rate_per_kg_rupees, rate_per_m3_rupees, rate_per_ft_rupees,
                purchase_rate_per_kg_rupees, purchase_rate_per_m3_rupees, purchase_rate_per_ft_rupees,
                status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            trip_id, material_id, d.get('description'), d.get('weight_kg'), d.get('volume_m3'), d.get('height_ft'),
            d.get('rate_per_kg_rupees'), d.get('rate_per_m3_rupees'), d.get('rate_per_ft_rupees'),
            d.get('purchase_rate_per_kg_rupees'), d.get('purchase_rate_per_m3_rupees'), d.get('purchase_rate_per_ft_rupees'),
            d.get('status','PLANNED'), now_ist_str(), now_ist_str()
        ))
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.close(); return jsonify({'error': str(e)}), 400
    cid = cur.lastrowid; conn.close(); return jsonify({'id': cid}), 201

# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------
if __name__ == '__main__':
    app.run(debug=True)
