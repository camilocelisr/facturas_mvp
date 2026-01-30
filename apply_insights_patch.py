import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAIN = ROOT / "main.py"
HTML = ROOT / "templates" / "index.html"

main_txt = MAIN.read_text(encoding="utf-8")
html_txt = HTML.read_text(encoding="utf-8")

# ---------- 1) Patch main.py (API /api/insights) ----------
if "/api/insights" not in main_txt:
    # Ensure needed imports exist
    if "from fastapi import" in main_txt and "Query" not in main_txt:
        main_txt = re.sub(
            r"from fastapi import ([^\n]+)",
            lambda m: m.group(0) + (", Query" if "Query" not in m.group(1) else ""),
            main_txt,
            count=1
        )
    elif "from fastapi import" not in main_txt:
        # Minimal import injection at top if missing
        main_txt = "from fastapi import Query\n" + main_txt

    # Append endpoint at end (safe)
    endpoint = r'''

# ===================== INSIGHTS (v1) =====================
from fastapi import Query

def _prev_month(month: str) -> str:
    # month: YYYY-MM
    y, m = month.split("-")
    y = int(y); m = int(m)
    if m == 1:
        return f"{y-1}-12"
    return f"{y}-{m-1:02d}"

@app.get("/api/insights")
def api_insights(month: str = Query(..., pattern=r"^\d{4}-\d{2}$")):
    """
    Devuelve insights agregados del mes:
    - total/count
    - variación vs mes anterior
    - top categoría / top comercio
    - distribución por categoría (top 5)
    """
    conn = db()
    cur = conn.cursor()

    # Mes actual
    cur.execute("""
        SELECT
            COUNT(*) as cnt,
            COALESCE(SUM(total),0) as sum_total
        FROM invoices
        WHERE month=?
    """, (month,))
    row = cur.fetchone()
    cnt = int(row["cnt"]) if row else 0
    sum_total = float(row["sum_total"]) if row else 0.0

    # Mes anterior
    pm = _prev_month(month)
    cur.execute("""
        SELECT COALESCE(SUM(total),0) as sum_total
        FROM invoices
        WHERE month=?
    """, (pm,))
    prow = cur.fetchone()
    prev_total = float(prow["sum_total"]) if prow else 0.0

    # Variación %
    if prev_total > 0:
        delta_pct = (sum_total - prev_total) / prev_total * 100.0
    else:
        delta_pct = None  # no comparable

    # Top categoría por monto
    cur.execute("""
        SELECT COALESCE(categoria,'Sin clasificar') as cat, COALESCE(SUM(total),0) as s
        FROM invoices
        WHERE month=?
        GROUP BY COALESCE(categoria,'Sin clasificar')
        ORDER BY s DESC
        LIMIT 1
    """, (month,))
    top_cat_row = cur.fetchone()
    top_categoria = top_cat_row["cat"] if top_cat_row else "—"
    top_cat_total = float(top_cat_row["s"]) if top_cat_row else 0.0

    # Top comercio por monto
    cur.execute("""
        SELECT COALESCE(emisor,'—') as mer, COALESCE(SUM(total),0) as s
        FROM invoices
        WHERE month=?
        GROUP BY COALESCE(emisor,'—')
        ORDER BY s DESC
        LIMIT 1
    """, (month,))
    top_mer_row = cur.fetchone()
    top_comercio = top_mer_row["mer"] if top_mer_row else "—"
    top_mer_total = float(top_mer_row["s"]) if top_mer_row else 0.0

    # Distribución por categoría (top 5)
    cur.execute("""
        SELECT COALESCE(categoria,'Sin clasificar') as cat, COALESCE(SUM(total),0) as s
        FROM invoices
        WHERE month=?
        GROUP BY COALESCE(categoria,'Sin clasificar')
        ORDER BY s DESC
        LIMIT 5
    """, (month,))
    cats = [{"categoria": r["cat"], "total": float(r["s"])} for r in cur.fetchall()]

    conn.close()

    # % categoría
    dist = []
    for c in cats:
        pct = (c["total"] / sum_total * 100.0) if sum_total > 0 else 0.0
        dist.append({**c, "pct": pct})

    return {
        "month": month,
        "count": cnt,
        "total": sum_total,
        "prev_month": pm,
        "prev_total": prev_total,
        "delta_pct": delta_pct,
        "top_categoria": {"name": top_categoria, "total": top_cat_total},
        "top_comercio": {"name": top_comercio, "total": top_mer_total},
        "dist_top5": dist
    }
# ==========================================================
'''
    main_txt = main_txt.rstrip() + "\n" + endpoint

MAIN.write_text(main_txt, encoding="utf-8")

# ---------- 2) Patch templates/index.html (panel Insights) ----------
# Insert a panel under KPIs if not present
if 'id="insightsCard"' not in html_txt:
    # Add Insights card just after KPI section
    html_txt = html_txt.replace(
        '</div>\n\n    <div id="errorBox" class="err"></div>',
        '''</div>

    <div class="card" id="insightsCard" style="margin-top:14px;background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.18);color:#fff;">
      <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:center;">
        <div style="font-weight:900;">Insights del mes</div>
        <div id="insightsMeta" style="color:#cfe0ff;font-size:12px;">—</div>
      </div>
      <div id="insightsBody" style="margin-top:10px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;">
        <div style="background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.14);border-radius:14px;padding:10px;">
          <div style="color:#cfe0ff;font-size:12px;font-weight:800;">Cambio vs mes anterior</div>
          <div id="insDelta" style="font-size:18px;font-weight:900;margin-top:4px;">—</div>
        </div>
        <div style="background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.14);border-radius:14px;padding:10px;">
          <div style="color:#cfe0ff;font-size:12px;font-weight:800;">Top comercio</div>
          <div id="insTopMer" style="font-size:18px;font-weight:900;margin-top:4px;">—</div>
          <div id="insTopMer2" style="color:#cfe0ff;font-size:12px;margin-top:2px;">—</div>
        </div>
        <div style="background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.14);border-radius:14px;padding:10px;">
          <div style="color:#cfe0ff;font-size:12px;font-weight:800;">Top categoría</div>
          <div id="insTopCat" style="font-size:18px;font-weight:900;margin-top:4px;">—</div>
          <div id="insTopCat2" style="color:#cfe0ff;font-size:12px;margin-top:2px;">—</div>
        </div>
        <div style="background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.14);border-radius:14px;padding:10px;">
          <div style="color:#cfe0ff;font-size:12px;font-weight:800;">Top categorías (mix)</div>
          <div id="insDist" style="margin-top:6px;color:#fff;font-size:13px;line-height:1.35;">—</div>
        </div>
      </div>
    </div>

    <div id="errorBox" class="err"></div>'''
    )

# Add JS fetch inside load(month) if not present
if "fetch(`/api/insights?month=" not in html_txt:
    html_txt = html_txt.replace(
        "calcKPIs(items);",
        """calcKPIs(items);

    // INSIGHTS
    try{
      const r2 = await fetch(`/api/insights?month=${encodeURIComponent(month)}`);
      if(r2.ok){
        const ins = await r2.json();
        const meta = document.getElementById("insightsMeta");
        const delta = document.getElementById("insDelta");
        const topMer = document.getElementById("insTopMer");
        const topMer2 = document.getElementById("insTopMer2");
        const topCat = document.getElementById("insTopCat");
        const topCat2 = document.getElementById("insTopCat2");
        const dist = document.getElementById("insDist");

        meta.textContent = `Comparando ${ins.prev_month} → ${ins.month}`;

        if(ins.delta_pct === null){
          delta.textContent = "— (sin mes anterior)";
          delta.style.color = "#fff";
        }else{
          const sign = ins.delta_pct >= 0 ? "↑" : "↓";
          delta.textContent = `${sign} ${Math.abs(ins.delta_pct).toFixed(1)}%`;
          delta.style.color = ins.delta_pct >= 0 ? "#b7ffd5" : "#ffd1d1";
        }

        topMer.textContent = ins.top_comercio?.name || "—";
        topMer2.textContent = `$${money(ins.top_comercio?.total || 0)}`;

        topCat.textContent = ins.top_categoria?.name || "—";
        topCat2.textContent = `$${money(ins.top_categoria?.total || 0)}`;

        const lines = (ins.dist_top5 || []).map(x => `• ${x.categoria}: ${x.pct.toFixed(0)}%`).join("<br/>");
        dist.innerHTML = lines || "—";
      }
    }catch(e){
      // no bloquear UI por insights
    }
"""
    )

HTML.write_text(html_txt, encoding="utf-8")
print("✅ Insights patch aplicado (main.py + templates/index.html)")
