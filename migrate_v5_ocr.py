import sqlite3, os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE_DIR, "app.db")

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

# OCR / recibos
add_col("receipt_text", "TEXT")
add_col("receipt_parse_json", "TEXT")   # para guardar lo detectado (json string)
add_col("autofill_source", "TEXT")      # cfdi | ocr | user

conn.commit()
conn.close()
print("✅ Migración v5 (OCR) lista.")
