import os
import sqlite3
import config

# made up numbers, only for testing the API
SAMPLE_ROWS = [
    ("all", "2025-01", 100.0, 100.0, 120, 0, 1),
    ("all", "2025-02", 98.5, 98.0, 135, 0, 1),
    ("suv", "2025-01", 105.0, 104.0, 30, 1, 1),
]

def seed(db_path):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    with open(os.path.join(config.BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.executemany("INSERT INTO price_index VALUES (?, ?, ?, ?, ?, ?, ?)", SAMPLE_ROWS)
    conn.commit()
    conn.close()

if __name__ == "__main__":
    seed(config.DATABASE_PATH)
