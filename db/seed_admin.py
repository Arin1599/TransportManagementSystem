
#!/usr/bin/env python3
import sqlite3
from datetime import datetime, timezone
from werkzeug.security import generate_password_hash
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'tms.db')

def main():
    username = 'admin'
    password = 'admin123'  # 🔐 Change this in production!
    role = 'ADMIN'

    conn = sqlite3.connect(DB_PATH)
    conn.execute('PRAGMA foreign_keys=ON;')
    cur = conn.cursor()

    # Ensure the user table exists
    cur.execute("""
        SELECT name FROM sqlite_master WHERE type='table' AND name='user';
    """)
    if cur.fetchone() is None:
        print("Error: 'user' table not found. Run migrations first (001_init.sql).")
        conn.close()
        return

    # Check if admin exists
    cur.execute("SELECT id FROM user WHERE username=?", (username,))
    row = cur.fetchone()

    if row:
        print('Admin user already exists with id', row[0])
    else:
        now = datetime.now(timezone.utc).isoformat()
        cur.execute(
            "INSERT INTO user (username, password_hash, role, is_active, created_at, updated_at) "
            "VALUES (?, ?, ?, 1, ?, ?)",
            (username, generate_password_hash(password), role, now, now)
        )
        conn.commit()
        print('Admin user created:', username)

    conn.close()

if __name__ == '__main__':
    main()
