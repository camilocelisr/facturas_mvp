import re
from pathlib import Path

p = Path("main.py")
txt = p.read_text(encoding="utf-8")

changed = False

# 1) Insertar helper learn_from_invoice() si no existe
if "def learn_from_invoice(" not in txt:
    # intentamos insertarlo después de normalize_text o al inicio de helpers
    insert_after_candidates = [
        r"def normalize_text\(.*?\):.*?\n(?=def |\n@app|\Z)",
        r"def db\(.*?\):.*?\n(?=def |\n@app|\Z)",
    ]
    helper = """
def learn_from_invoice(uuid: str, categoria: str, deducible: str):
    \"\"\"Aprendizaje invisible: cuando el usuario corrige categoría/deducible,
    guardamos feedback y generamos una regla 'learned' por proveedor.\"\"\"
    conn = db()
    cur = conn.cursor()

    # 1) Traer emisor/emisor_norm del movimiento
    row = cur.execute(
        "SELECT emisor, emisor_norm FROM invoices WHERE uuid=?",
        (uuid,)
    ).fetchone()
    if not row:
        conn.close()
        return

    emisor = row[0] or ""
    emisor_norm = row[1] or ""

    # si emisor_norm está vacío, lo calculamos al vuelo
    if not emisor_norm and 'normalize_text' in globals():
        emisor_norm = normalize_text(emisor)

    if not emisor_norm:
        conn.close()
        return

    now = datetime.now().isoformat(timespec="seconds")

    # 2) Upsert a merchant_feedback (verdad del usuario)
    cur.execute(
        \"\"\"
        INSERT INTO merchant_feedback (emisor_norm, categoria, deducible, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(emisor_norm) DO UPDATE SET
          categoria=excluded.categoria,
          deducible=excluded.deducible,
          updated_at=excluded.updated_at
        \"\"\",
        (emisor_norm, categoria, deducible, now)
    )

    # 3) Upsert a merchant_rules como regla exacta (source='learned')
    # Usamos regex exacta del emisor_norm para que mate ambigüedad.
    # Nota: merchant_rules.pattern se evalúa contra texto normalizado (UPPER).
    pattern = re.escape(emisor_norm)

    # Si ya existe una regla learned para ese patrón, la actualizamos.
    cur.execute(
        \"\"\"
        INSERT INTO merchant_rules (pattern, categoria, deducible, priority, confidence, source)
        VALUES (?, ?, ?, 95, 0.97, 'learned')
        ON CONFLICT(pattern) DO UPDATE SET
          categoria=excluded.categoria,
          deducible=excluded.deducible,
          priority=95,
          confidence=0.97,
          source='learned'
        \"\"\",
        (pattern, categoria, deducible)
    )

    conn.commit()
    conn.close()
"""
    inserted = False
    for pat in insert_after_candidates:
        m = re.search(pat, txt, flags=re.DOTALL)
        if m:
            pos = m.end()
            txt = txt[:pos] + "\n" + helper + "\n" + txt[pos:]
            inserted = True
            changed = True
            break
    if not inserted:
        # fallback: insertar al inicio después de imports (antes de app = FastAPI si existe)
        m = re.search(r"(app\s*=\s*FastAPI\(\).*\n)", txt)
        if m:
            pos = m.start()
            txt = txt[:pos] + helper + "\n" + txt[pos:]
            changed = True

# 2) Asegurar que classify consulte primero merchant_feedback (si existe función classify_* típica)
# Buscamos una función de clasificación donde se calcule emisor_norm o se usen reglas.
# Insertamos un bloque "feedback primero" antes de evaluar merchant_rules.
def inject_feedback_first(code: str) -> str:
    global changed
    if "merchant_feedback" in code and "cat_source" in code and "feedback primero" in code:
        return code  # ya estaba

    # buscamos un punto común: después de calcular emisor_norm
    m = re.search(r"(emisor_norm\s*=\s*normalize_text\(.*?\)\s*\n)", code)
    if not m:
        return code

    block = """
    # feedback primero (aprendizaje del usuario)
    conn = db()
    cur = conn.cursor()
    fb = cur.execute(
        "SELECT categoria, deducible FROM merchant_feedback WHERE emisor_norm=?",
        (emisor_norm,)
    ).fetchone()
    conn.close()
    if fb:
        return {
            "categoria": fb[0],
            "deducible": fb[1],
            "confidence": 0.99,
            "cat_source": "learned"
        }
"""
    pos = m.end()
    code2 = code[:pos] + block + code[pos:]
    changed = True
    return code2

# intentamos localizar una función classify_merchant / classify_emisor / classify_vendor
func_candidates = [
    r"def\s+classify_[a-zA-Z0-9_]+\s*\(.*?\):.*?\n(?=\n@app|\Z)",
]
for pat in func_candidates:
    m = re.search(pat, txt, flags=re.DOTALL)
    if m:
        orig = m.group(0)
        patched = inject_feedback_first(orig)
        if patched != orig:
            txt = txt.replace(orig, patched)
        break

# 3) Hook: cuando se actualiza una invoice desde UI (/api/invoice/update), llamar learn_from_invoice()
# Buscamos el endpoint por ruta.
m = re.search(r"@app\.post\([\"']\/api\/invoice\/update[\"']\).*?\n(.*?)(?=\n@app|\Z)", txt, flags=re.DOTALL)
if m:
    block = m.group(0)
    if "learn_from_invoice(" not in block:
        # Insertar llamada justo después de actualizar invoices
        # Buscamos conn.commit() dentro del handler y metemos learn antes del commit o antes del return.
        def add_call(b: str) -> str:
            global changed
            # mejor: antes del conn.commit() final si existe
            mm = re.search(r"\n\s*conn\.commit\(\)\s*\n", b)
            call = "\n    # aprendizaje invisible\n    learn_from_invoice(uuid, categoria, deducible)\n"
            if mm and "learn_from_invoice" not in b:
                pos = mm.start()
                b2 = b[:pos] + call + b[pos:]
                changed = True
                return b2
            # fallback: antes de return
            mm2 = re.search(r"\n\s*return\s+", b)
            if mm2 and "learn_from_invoice" not in b:
                pos = mm2.start()
                b2 = b[:pos] + call + b[pos:]
                changed = True
                return b2
            return b

        new_block = add_call(block)
        txt = txt.replace(block, new_block)
else:
    # si no existe endpoint exacto, no tocamos nada
    pass

# 4) Asegurar que merchant_rules tenga UNIQUE(pattern) para permitir ON CONFLICT(pattern)
# Si no lo tiene, el insert ON CONFLICT(pattern) falla.
# Revisamos CREATE TABLE merchant_rules y si no incluye UNIQUE(pattern), avisamos.
if "CREATE TABLE IF NOT EXISTS merchant_rules" in txt and "UNIQUE(pattern)" not in txt:
    # no lo cambiamos automáticamente aquí; avisamos al final
    pass

p.write_text(txt, encoding="utf-8")

print("✅ Patch aplicado." if changed else "ℹ️ No hubo cambios (probablemente ya estaba aplicado).")
print("Siguiente: asegúrate de que merchant_rules tenga UNIQUE(pattern).")
