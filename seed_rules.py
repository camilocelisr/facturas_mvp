import sqlite3

DB="app.db"
conn = sqlite3.connect(DB)
cur = conn.cursor()

rules = [
  # Transporte
  ("UBER", "Transporte", "depende", 10, 0.90),
  ("DIDI", "Transporte", "depende", 10, 0.90),

  # Delivery
  ("RAPPI", "Delivery / Mensajería", "depende", 10, 0.88),

  # Telcos / Internet
  ("TELCEL|RADIOMOVIL", "Telefonía", "depende", 10, 0.90),
  ("MOVISTAR", "Telefonía", "depende", 10, 0.88),
  ("AT\\&T|ATT", "Telefonía", "depende", 10, 0.88),
  ("TOTALPLAY", "Internet", "depende", 10, 0.90),
  ("IZZI", "Internet", "depende", 10, 0.88),
  ("MEGACABLE", "Internet", "depende", 10, 0.88),

  # Gasolineras
  ("PEMEX", "Gasolina", "depende", 10, 0.90),
  ("SHELL", "Gasolina", "depende", 10, 0.88),
  ("BP", "Gasolina", "depende", 10, 0.86),
  ("REPSOL", "Gasolina", "depende", 10, 0.86),
  ("MOBIL", "Gasolina", "depende", 10, 0.86),
  ("OXXO\\s*GAS", "Gasolina", "depende", 10, 0.86),
  ("GASOLIN|ESTACION\\s*DE\\s*SERVICIO|SERVICIO\\s*GAS", "Gasolina", "depende", 50, 0.80),

  # Restaurantes (heurística)
  ("RESTAURANTE|TAQUER|CAF(E|É)|BAR|COMEDOR", "Alimentos", "depende", 60, 0.78),

  # Administración / Condominio
  ("CONDOMINIO|ADMINISTRACION|ADMINISTRACIÓN|MANTENIMIENTO|INMOBILI", "Renta / Administración", "depende", 20, 0.86),

  # Retail / marketplaces (opcionales)
  ("AMAZON", "Compras / Insumos", "depende", 60, 0.78),
  ("MERCADOLIBRE|MERCADO\\s*LIBRE", "Compras / Insumos", "depende", 60, 0.78),
]

# Insert evitando duplicados exactos
for pattern, cat, ded, pri, conf in rules:
    cur.execute("""
      INSERT INTO merchant_rules (pattern, categoria, deducible, priority, confidence, source)
      SELECT ?,?,?,?,?, 'seed'
      WHERE NOT EXISTS (
        SELECT 1 FROM merchant_rules WHERE pattern=? AND categoria=? AND deducible=?
      )
    """, (pattern, cat, ded, pri, conf, pattern, cat, ded))

conn.commit()
conn.close()
print("✅ Reglas seed cargadas.")
