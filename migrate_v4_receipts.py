import sqlite3

DB="app.db"
conn = sqlite3.connect(DB)
cur = conn.cursor()

def add_col(name, typ):
    try:
        cur.execute(f"ALTER TABLE invoices ADD COLUMN {name} {typ}")
        print("OK columna:", name)
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e).lower():
            print("YA EXISTE:", name)
        else:
            raise

add_col("receipt_path", "TEXT")
add_col("receipt_mime", "TEXT")

conn.commit()
conn.close()
print("✅ Migración v4 (receipts) lista.")
