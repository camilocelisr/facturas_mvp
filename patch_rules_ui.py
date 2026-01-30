from pathlib import Path
import re

p = Path("templates/index.html")
html = p.read_text(encoding="utf-8")

if "Panel de reglas" in html or "rulesPanel" in html:
    print("✅ index.html ya tiene panel de reglas. No hice cambios.")
    raise SystemExit(0)

panel = r'''
  <!-- =========================
       Panel de reglas (autocategorización)
       ========================= -->
  <div class="wrap" style="margin-top:18px;">
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:12px;flex-wrap:wrap;">
        <div>
          <div style="font-weight:900;font-size:16px;">Panel de reglas</div>
          <div class="muted">Crea reglas para auto-categorizar por proveedor (ej. RAPPI → Alimentos).</div>
        </div>
        <button class="btn btn2" id="reloadRulesBtn" type="button">Recargar reglas</button>
      </div>

      <form id="ruleForm" style="display:grid;grid-template-columns:2fr 1fr 1fr 1fr;gap:10px;margin-top:12px;align-items:end;">
        <div>
          <div class="muted" style="font-size:12px;margin-bottom:6px;">Pattern (regex simple)</div>
          <input name="pattern" placeholder="Ej. RAPPI|RAPPI\\s*PAY|UBER" required />
        </div>
        <div>
          <div class="muted" style="font-size:12px;margin-bottom:6px;">Categoría</div>
          <select name="categoria">
            <option>Alimentos</option>
            <option>Transporte</option>
            <option>Servicios (telco/internet)</option>
            <option>Gasolina</option>
            <option>Restaurantes</option>
            <option>Compras / Insumos</option>
            <option>Renta / Vivienda</option>
            <option>Salud</option>
            <option>Suscripciones</option>
            <option>Otros</option>
          </select>
        </div>
        <div>
          <div class="muted" style="font-size:12px;margin-bottom:6px;">Deducible</div>
          <select name="deducible">
            <option value="depende">depende</option>
            <option value="si">si</option>
            <option value="no">no</option>
          </select>
        </div>
        <div>
          <button class="btn" type="submit">Agregar regla</button>
        </div>
      </form>

      <div style="margin-top:12px;overflow:auto;">
        <table>
          <thead>
            <tr>
              <th>ID</th><th>Pattern</th><th>Categoría</th><th>Deducible</th><th>Prioridad</th><th>Conf.</th><th>Source</th><th></th>
            </tr>
          </thead>
          <tbody id="rulesBody">
            <tr><td colspan="8" class="muted">Cargando reglas…</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

<script>
  async function loadRules(){
    try{
      const res = await fetch("/api/rules");
      const rules = await res.json();
      const tb = document.getElementById("rulesBody");
      if(!rules.length){
        tb.innerHTML = `<tr><td colspan="8" class="muted">No hay reglas aún.</td></tr>`;
        return;
      }
      tb.innerHTML = rules.map(r => `
        <tr>
          <td>${r.id}</td>
          <td style="font-family:ui-monospace, SFMono-Regular, Menlo, monospace; font-size:12px;">${(r.pattern||"").replaceAll("<","&lt;")}</td>
          <td><b>${r.categoria||"—"}</b></td>
          <td>${r.deducible||"—"}</td>
          <td>${r.priority ?? ""}</td>
          <td>${Math.round((r.confidence||0)*100)}%</td>
          <td class="muted">${r.source||""}</td>
          <td style="text-align:right;">
            <button class="btn btn2" data-rule-id="${r.id}" type="button">Borrar</button>
          </td>
        </tr>
      `).join("");

      tb.querySelectorAll("button[data-rule-id]").forEach(btn=>{
        btn.addEventListener("click", async ()=>{
          const id = btn.getAttribute("data-rule-id");
          const fd = new FormData();
          fd.set("id", id);
          const del = await fetch("/api/rules/delete", { method:"POST", body: fd });
          if(!del.ok){ setError(await del.text()); return; }
          loadRules();
        });
      });
    }catch(e){
      setError("No pude cargar reglas. Revisa consola/terminal.");
    }
  }

  document.getElementById("ruleForm").addEventListener("submit", async (e)=>{
    e.preventDefault(); setError("");
    const fd = new FormData(e.target);
    const res = await fetch("/api/rules/add", { method:"POST", body: fd });
    if(!res.ok){ setError(await res.text()); return; }
    e.target.reset();
    loadRules();
  });

  document.getElementById("reloadRulesBtn").addEventListener("click", loadRules);

  // Cargar al inicio
  loadRules();
</script>
'''

# Insertar antes de </body>
new_html = re.sub(r"</body>", panel + "\n</body>", html, flags=re.IGNORECASE)
p.write_text(new_html, encoding="utf-8")
print("✅ Listo: agregué Panel de reglas a templates/index.html")
