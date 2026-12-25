import os
import sqlite3
import config

def seed(db_path):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    with open(os.path.join(config.BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.execute("DELETE FROM price_index")   # so re-running doesn't duplicate
    rows = [
        ("all", "2025-01", 100.0, 100.0, 120, 0),
        ("all", "2025-02", 98.5, 98.0, 135, 0),
        ("suv", "2025-01", 105.0, 104.0, 30, 1),
    ]
    conn.executemany("INSERT INTO price_index VALUES (?, ?, ?, ?, ?, ?)", rows)
    conn.commit()
    conn.close()

if __name__ == "__main__":
    seed(config.DATABASE_PATH)
