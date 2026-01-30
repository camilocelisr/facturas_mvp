import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAIN = ROOT / "main.py"
HTML = ROOT / "templates" / "index.html"

main_txt = MAIN.read_text(encoding="utf-8")
html_txt = HTML.read_text(encoding="utf-8")

# =============== Patch main.py (API /api/fiscal) ===============
if "/api/fiscal" not in main_txt:
    # Asegura Query import (sin romper nada)
    if "from fastapi import" in main_txt and "Query" not in main_txt:
        main_txt = re.sub(
            r"from fastapi import ([^\n]+)",
            lambda m: m.group(0) + (", Query" if "Query" not in m.group(1) else ""),
            main_txt,
            count=1
        )

    endpoint = r'''

# ===================== FISCAL INSIGHTS (v1) =====================
from fastapi import Query

@app.get("/api/fiscal")
def api_fiscal(month: str = Query(..., pattern=r"^\d{4}-\d{2}$")):
    """
    Insights fiscales simples:
    - Total deducible (si)
    - Total no deducible (no)
    - Total "depende" (requiere revisión)
    - % deducible sobre el total del mes
    """
    conn = db()
    cur = conn.cursor()

    # Total del mes
    cur.execute("""
        SELECT COALESCE(SUM(total),0) as s
        FROM invoices
        WHERE month=?
    """, (month,))
    total_mes = float(cur.fetchone()["s"])

    # Normalizamos deducible a minúsculas
    cur.execute("""
        SELECT
          COALESCE(SUM(CASE WHEN LOWER(COALESCE(deducible,''))='si' THEN total ELSE 0 END),0) as ded_si,
          COALESCE(SUM(CASE WHEN LOWER(COALESCE(deducible,''))='no' THEN total ELSE 0 END),0) as ded_no,
          COALESCE(SUM(CASE
              WHEN LOWER(COALESCE(deducible,''))='depende' OR COALESCE(deducible,'')='' THEN total
              ELSE 0
          END),0) as ded_dep
        FROM invoices
        WHERE month=?
    """, (month,))
    r = cur.fetchone()
    conn.close()

    ded_si = float(r["ded_si"])
    ded_no = float(r["ded_no"])
    ded_dep = float(r["ded_dep"])

    pct_deducible = (ded_si / total_mes * 100.0) if total_mes > 0 else 0.0

    # “Score” simple para UI (no es asesoría fiscal): más depende = más pendiente
    review_count = 0
    try:
        conn = db()
        cur = conn.cursor()
        cur.execute("""
            SELECT COUNT(*) as c
            FROM invoices
            WHERE month=? AND (LOWER(COALESCE(deducible,''))='depende' OR COALESCE(deducible,'')='')
        """, (month,))
        review_count = int(cur.fetchone()["c"])
        conn.close()
    except Exception:
        pass

    return {
        "month": month,
        "total_mes": total_mes,
        "deducible_si": ded_si,
        "no_deducible": ded_no,
        "depende": ded_dep,
        "pct_deducible": pct_deducible,
        "pendientes_revision": review_count
    }
# ================================================================
'''
    main_txt = main_txt.rstrip() + "\n" + endpoint

MAIN.write_text(main_txt, encoding="utf-8")

# =============== Patch index.html (Fiscal Card + fetch) ===============
# 1) Insertar tarjeta fiscal bajo la tarjeta de insights del mes
if 'id="fiscalCard"' not in html_txt:
    html_txt = html_txt.replace(
        'id="insightsCard"',
        'id="insightsCard"'
    )

    # Insertamos fiscalCard inmediatamente después de insightsCard (si existe)
    marker = '    <div class="card" id="insightsCard"'
    if marker in html_txt:
        parts = html_txt.split(marker, 1)
        before = parts[0]
        rest = marker + parts[1]

        # Encontrar el cierre de esa card (primer </div> que cierra la card)
        # Simplificación segura: insertamos fiscalCard justo antes de <div id="errorBox"
        if '<div id="errorBox"' in rest:
            rest = rest.replace(
                '<div id="errorBox"',
                '''<div class="card" id="fiscalCard" style="margin-top:12px;background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.18);color:#fff;">
      <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:center;">
        <div style="font-weight:900;">Fiscal (SAT-ready)</div>
        <div id="fiscalMeta" style="color:#cfe0ff;font-size:12px;">Deducible vs No deducible</div>
      </div>

      <div style="margin-top:10px;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;">
        <div style="background:rgba(183,255,213,.10);border:1px solid rgba(183,255,213,.25);border-radius:14px;padding:10px;">
          <div style="color:#cfe0ff;font-size:12px;font-weight:800;">Deducible (Sí)</div>
          <div id="fDedSi" style="font-size:18px;font-weight:900;margin-top:4px;">—</div>
          <div id="fDedPct" style="color:#cfe0ff;font-size:12px;margin-top:2px;">—</div>
        </div>

        <div style="background:rgba(255,209,209,.10);border:1px solid rgba(255,209,209,.25);border-radius:14px;padding:10px;">
          <div style="color:#cfe0ff;font-size:12px;font-weight:800;">No deducible</div>
          <div id="fDedNo" style="font-size:18px;font-weight:900;margin-top:4px;">—</div>
          <div style="color:#cfe0ff;font-size:12px;margin-top:2px;">Impacta menos</div>
        </div>

        <div style="background:rgba(255,243,205,.12);border:1px solid rgba(255,243,205,.25);border-radius:14px;padding:10px;">
          <div style="color:#cfe0ff;font-size:12px;font-weight:800;">Depende</div>
          <div id="fDep" style="font-size:18px;font-weight:900;margin-top:4px;">—</div>
          <div id="fPend" style="color:#cfe0ff;font-size:12px;margin-top:2px;">—</div>
        </div>

        <div style="background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.14);border-radius:14px;padding:10px;">
          <div style="color:#cfe0ff;font-size:12px;font-weight:800;">Checklist</div>
          <div id="fChecklist" style="margin-top:6px;color:#fff;font-size:13px;line-height:1.35;">
            • Revisa “Depende”<br/>
            • Ajusta categoría si aplica<br/>
            • Exporta CSV para tu contador
          </div>
        </div>
      </div>

      <div style="margin-top:10px;color:#cfe0ff;font-size:12px;">
        Nota: Esto no es asesoría fiscal. Te ayuda a ordenar y preparar tu info para declarar.
      </div>
    </div>

    <div id="errorBox"''',
                1
            )

        html_txt = before + rest

# 2) Agregar fetch fiscal dentro de load(month)
if "fetch(`/api/fiscal?month=" not in html_txt:
    # Insertamos después del bloque de insights (si existe)
    insert_after = "    // INSIGHTS"
    if insert_after in html_txt:
        html_txt = html_txt.replace(
            "    // INSIGHTS",
            """    // INSIGHTS"""
        )

    # Añadimos un bloque al final de load(), antes de cerrar try/catch o antes del return.
    # Buscamos un punto estable: después del fetch de /api/insights (si ya existe)
    key = "const lines = (ins.dist_top5 || []).map"
    if key in html_txt:
        html_txt = html_txt.replace(
            key,
            key + """

        // FISCAL
        try{
          const r3 = await fetch(`/api/fiscal?month=${encodeURIComponent(month)}`);
          if(r3.ok){
            const f = await r3.json();
            const fDedSi = document.getElementById("fDedSi");
            const fDedPct = document.getElementById("fDedPct");
            const fDedNo = document.getElementById("fDedNo");
            const fDep = document.getElementById("fDep");
            const fPend = document.getElementById("fPend");

            if(fDedSi) fDedSi.textContent = `$${money(f.deducible_si || 0)}`;
            if(fDedPct) fDedPct.textContent = `${(f.pct_deducible || 0).toFixed(0)}% del total`;
            if(fDedNo) fDedNo.textContent = `$${money(f.no_deducible || 0)}`;
            if(fDep) fDep.textContent = `$${money(f.depende || 0)}`;
            if(fPend) fPend.textContent = `${f.pendientes_revision || 0} pendientes`;
          }
        }catch(e){
          // no bloquear UI por fiscal
        }
"""
        )

HTML.write_text(html_txt, encoding="utf-8")

print("✅ Fiscal patch aplicado (main.py + templates/index.html)")
