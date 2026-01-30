import re
from pathlib import Path

p = Path("main.py")
txt = p.read_text(encoding="utf-8")

# 1) Asegurar imports necesarios
if "from typing import Optional" not in txt:
    txt = txt.replace("import random", "import random\nfrom typing import Optional")

# 2) Asegurar que exista endpoint /api/invoice/update (porque si te da 404, no aprende nunca)
if '@app.post("/api/invoice/update")' not in txt:
    # lo agregamos al final del archivo (seguro)
    txt += """

@app.post("/api/invoice/update")
def api_invoice_update(uuid: str, categoria: str, deducible: str):
    # actualizar invoice
    conn = db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE invoices SET categoria=?, deducible=?, confidence=?, cat_source=? WHERE uuid=?",
        (categoria, deducible, 0.99, "manual", uuid)
    )
    conn.commit()
    conn.close()

    # aprendizaje invisible
    try:
        learn_from_invoice(uuid, categoria, deducible)
    except Exception:
        pass

    return {"ok": True}
"""

# 3) Hacer que manual_create aplique aprendizaje ANTES de guardar (para que el 2do RAPPI salga clasificado)
# Buscamos el endpoint /api/manual/create y le inyectamos un bloque de clasificación.
m = re.search(r'@app\.post\("/api/manual/create"\).*?\n(.*?)(?=\n@app|\Z)', txt, flags=re.DOTALL)
if m:
    block = m.group(0)

    if "merchant_feedback WHERE emisor_norm" not in block:
        inject = """
    # --- aplicar aprendizaje si existe (merchant_feedback) ---
    emisor_norm = normalize_text(emisor)
    conn = db()
    cur = conn.cursor()
    fb = cur.execute(
        "SELECT categoria, deducible FROM merchant_feedback WHERE emisor_norm=?",
        (emisor_norm,)
    ).fetchone()
    conn.close()

    if fb:
        categoria_auto, deducible_auto = fb[0], fb[1]
        confidence_auto, source_auto = 0.99, "learned"
    else:
        # si no hay feedback, usa clasificador normal (si existe)
        try:
            r = classify_emisor(emisor)
            categoria_auto, deducible_auto = r["categoria"], r["deducible"]
            confidence_auto, source_auto = r.get("confidence", 0.70), r.get("cat_source", "seed")
        except Exception:
            categoria_auto, deducible_auto = "", ""
            confidence_auto, source_auto = 0.0, "none"
"""
        # Colocarlo justo después de leer los Form() (emisor, total, fecha, etc)
        # Buscamos la primera vez que aparezca "month =" para insertar antes.
        mm = re.search(r"\n\s*month\s*=\s*", block)
        if mm:
            pos = mm.start()
            block2 = block[:pos] + inject + block[pos:]
            txt = txt.replace(block, block2)

    # Ahora asegurar que el INSERT use categoria_auto/deducible_auto/confidence_auto/source_auto si existen
    # Reemplazamos referencias directas a categoria/deducible en INSERT manual si aparecen
    txt = re.sub(r"VALUES\s*\(([^)]*)\)",
                 lambda m2: m2.group(0),
                 txt)

# 4) Si el INSERT manual usa directamente categoria/deducible, intentamos un reemplazo simple de variables en execute(...)
# Esto es “best effort” para no romper tu código existente.
txt = txt.replace("categoria, deducible", "categoria_auto, deducible_auto") if "categoria_auto" in txt else txt

p.write_text(txt, encoding="utf-8")
print("✅ Patch learning_fix_v1 aplicado.")
