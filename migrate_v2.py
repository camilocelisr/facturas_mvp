import sqlite3

DB="app.db"
conn = sqlite3.connect(DB)
cur = conn.cursor()

# Asegura tabla invoices (por si existe vieja o nueva)
cur.execute("""
CREATE TABLE IF NOT EXISTS invoices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uuid TEXT UNIQUE,
  fecha TEXT,
  month TEXT,
  emisor TEXT,
  total REAL,
  moneda TEXT,
  created_at TEXT
)
""")

def add_col(name, typ):
    try:
        cur.execute(f"ALTER TABLE invoices ADD COLUMN {name} {typ}")
        print("OK columna:", name)
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e).lower():
            print("YA EXISTE:", name)
        else:
            raise

# Nuevas columnas para categorización
add_col("emisor_norm", "TEXT")
add_col("categoria", "TEXT")
add_col("deducible", "TEXT")
add_col("confidence", "REAL")
add_col("cat_source", "TEXT")  # rule|fuzzy|learned|manual

# Tabla de reglas
cur.execute("""
CREATE TABLE IF NOT EXISTS merchant_rules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pattern TEXT NOT NULL,
  categoria TEXT NOT NULL,
  deducible TEXT NOT NULL,
  priority INTEGER DEFAULT 100,
  confidence REAL DEFAULT 0.85,
  source TEXT DEFAULT 'seed'
)
""")

# Tabla de aprendizaje (cuando el usuario corrige)
cur.execute("""
CREATE TABLE IF NOT EXISTS merchant_feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  emisor_norm TEXT UNIQUE,
  categoria TEXT NOT NULL,
  deducible TEXT NOT NULL,
  updated_at TEXT NOT NULL
)
""")

conn.commit()
conn.close()
print("✅ Migración v2 lista.")
