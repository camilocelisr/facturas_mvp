import sqlite3, os

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.db")
conn = sqlite3.connect(DB)
cur = conn.cursor()

# Ver columnas e índices
idx = cur.execute("PRAGMA index_list('merchant_rules')").fetchall()
has_unique = False
for i in idx:
    # i: (seq, name, unique, origin, partial)
    if i[2] == 1:
        cols = cur.execute(f"PRAGMA index_info('{i[1]}')").fetchall()
        colnames = [c[2] for c in cols]
        if colnames == ["pattern"]:
            has_unique = True
            break

if has_unique:
    print("✅ Ya existe índice UNIQUE(pattern) en merchant_rules.")
    conn.close()
    raise SystemExit(0)

print("⚠️ No existe UNIQUE(pattern). Creándolo...")
cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_merchant_rules_pattern ON merchant_rules(pattern)")
conn.commit()
conn.close()
print("✅ Listo: UNIQUE(pattern) creado.")
