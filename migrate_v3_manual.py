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

# Para gastos sin CFDI
add_col("kind", "TEXT")          # cfdi | manual
add_col("nota", "TEXT")          # nota libre / referencia
add_col("metodo_pago", "TEXT")   # tarjeta | efectivo | transferencia | etc (opcional)

conn.commit()
conn.close()
print("✅ Migración v3 (manual) lista.")
