from pathlib import Path

main = Path("main.py")
txt = main.read_text(encoding="utf-8")

# Si ya existe, no hacemos nada
if "/api/rules" in txt or "def api_rules" in txt:
    print("✅ main.py ya tiene API de reglas. No hice cambios.")
    raise SystemExit(0)

block = r'''

# ---------------------------
# API Reglas de comercios (CRUD mínimo)
# ---------------------------

@app.get("/api/rules")
def api_rules():
    conn = db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, pattern, categoria, deducible, priority, confidence, source
        FROM merchant_rules
        ORDER BY priority DESC, id DESC
        LIMIT 300
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows

@app.post("/api/rules/add")
def api_rules_add(
    pattern: str = Form(...),
    categoria: str = Form(...),
    deducible: str = Form(...),
    priority: int = Form(80),
    confidence: float = Form(0.90),
):
    pattern = (pattern or "").strip()
    if not pattern:
        return PlainTextResponse("Pattern vacío.", status_code=400)

    conn = db()
    cur = conn.cursor()
    cur.execute("""
      INSERT INTO merchant_rules (pattern, categoria, deducible, priority, confidence, source)
      VALUES (?,?,?,?,?, 'user')
    """, (pattern, categoria, deducible, priority, confidence))
    conn.commit()
    rule_id = cur.lastrowid
    conn.close()
    return {"ok": True, "id": rule_id}

@app.post("/api/rules/delete")
def api_rules_delete(id: int = Form(...)):
    conn = db()
    cur = conn.cursor()
    cur.execute("DELETE FROM merchant_rules WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return {"ok": True}
'''

main.write_text(txt + block, encoding="utf-8")
print("✅ Listo: agregué API de reglas a main.py")
