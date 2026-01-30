from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import Response, FileResponse, PlainTextResponse
from typing import Optional
import sqlite3, os, csv, re, unicodedata
from datetime import datetime
import xml.etree.ElementTree as ET

app = FastAPI()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "app.db")
RECEIPTS_DIR = os.path.join(BASE_DIR, "storage", "receipts")
os.makedirs(RECEIPTS_DIR, exist_ok=True)

# ---------------- DB helpers ----------------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def col_exists(cur, table, col):
    rows = cur.execute(f"PRAGMA table_info({table})").fetchall()
    return any(r[1] == col for r in rows)

def ensure_cols():
    conn = db()
    cur = conn.cursor()

    # Tabla principal
    cur.execute("""
    CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        uuid TEXT UNIQUE,
        fecha TEXT,
        month TEXT,
        emisor TEXT,
        emisor_norm TEXT,
        total REAL,
        moneda TEXT,
        created_at TEXT,
        categoria TEXT,
        deducible TEXT,
        confidence REAL DEFAULT 0.0,
        cat_source TEXT DEFAULT 'none',
        kind TEXT DEFAULT 'cfdi',
        nota TEXT,
        metodo_pago TEXT,
        receipt_path TEXT,
        receipt_mime TEXT
    )
    """)

    # Si venías de versiones previas, agrega columnas faltantes
    adds = [
        ("emisor_norm", "TEXT"),
        ("categoria", "TEXT"),
        ("deducible", "TEXT"),
        ("confidence", "REAL DEFAULT 0.0"),
        ("cat_source", "TEXT DEFAULT 'none'"),
        ("kind", "TEXT DEFAULT 'cfdi'"),
        ("nota", "TEXT"),
        ("metodo_pago", "TEXT"),
        ("receipt_path", "TEXT"),
        ("receipt_mime", "TEXT"),
    ]
    for c, t in adds:
        if not col_exists(cur, "invoices", c):
            cur.execute(f"ALTER TABLE invoices ADD COLUMN {c} {t}")

    # Reglas (seed + learned)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS merchant_rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pattern TEXT NOT NULL,
        categoria TEXT NOT NULL,
        deducible TEXT NOT NULL,
        priority INTEGER DEFAULT 50,
        confidence REAL DEFAULT 0.75,
        source TEXT DEFAULT 'seed'
    )
    """)
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_merchant_rules_pattern ON merchant_rules(pattern)")

    # Feedback (aprendizaje por corrección)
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

ensure_cols()

# ---------------- Normalización ----------------
def normalize_text(s: str) -> str:
    s = (s or "").strip()
    s = unicodedata.normalize("NFKD", s)
    s = "".join([c for c in s if not unicodedata.combining(c)])
    s = s.upper()

    junk = [
        "S.A. DE C.V.", "SA DE CV", "S A DE C V",
        "S. DE R.L. DE C.V.", "S DE RL DE CV", "S DE R L DE CV",
        "SAPI DE CV", "S.A.P.I. DE C.V.",
        "DE MEXICO", "MEXICO", "MÉXICO",
        "SOCIEDAD ANONIMA", "SOCIEDAD",
        "COMPANIA", "COMPAÑIA",
    ]
    for j in junk:
        s = s.replace(j, " ")

    s = re.sub(r"[^A-Z0-9\s&]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

# ---------------- Clasificación ----------------
def classify_emisor(emisor: str):
    em = normalize_text(emisor)

    conn = db()
    cur = conn.cursor()

    # 1) Feedback del usuario (máxima prioridad)
    fb = cur.execute(
        "SELECT categoria, deducible FROM merchant_feedback WHERE emisor_norm=?",
        (em,)
    ).fetchone()
    if fb:
        conn.close()
        return {
            "categoria": fb["categoria"],
            "deducible": fb["deducible"],
            "confidence": 0.99,
            "cat_source": "learned"
        }

    # 2) Reglas (regex)
    rules = cur.execute("""
        SELECT pattern, categoria, deducible, priority, confidence, source
        FROM merchant_rules
        ORDER BY priority DESC, confidence DESC
    """).fetchall()
    conn.close()

    for r in rules:
        try:
            if re.search(r["pattern"], em, flags=re.IGNORECASE):
                return {
                    "categoria": r["categoria"],
                    "deducible": r["deducible"],
                    "confidence": float(r["confidence"] or 0.75),
                    "cat_source": r["source"]
                }
        except re.error:
            continue

    return {"categoria": "", "deducible": "", "confidence": 0.0, "cat_source": "none"}

def learn_from_emisor(emisor: str, categoria: str, deducible: str):
    em = normalize_text(emisor)
    now = datetime.now().isoformat(timespec="seconds")

    conn = db()
    cur = conn.cursor()

    # merchant_feedback upsert
    cur.execute("""
      INSERT INTO merchant_feedback (emisor_norm, categoria, deducible, updated_at)
      VALUES (?,?,?,?)
      ON CONFLICT(emisor_norm) DO UPDATE SET
        categoria=excluded.categoria,
        deducible=excluded.deducible,
        updated_at=excluded.updated_at
    """, (em, categoria, deducible, now))

    # crear/actualizar regla learned exacta (match por texto normalizado)
    pattern = re.escape(em)
    cur.execute("""
      INSERT INTO merchant_rules (pattern, categoria, deducible, priority, confidence, source)
      VALUES (?,?,?,?,?,?)
      ON CONFLICT(pattern) DO UPDATE SET
        categoria=excluded.categoria,
        deducible=excluded.deducible,
        priority=excluded.priority,
        confidence=excluded.confidence,
        source=excluded.source
    """, (pattern, categoria, deducible, 95, 0.99, "learned"))

    conn.commit()
    conn.close()

# ---------------- CFDI parse ----------------
def parse_cfdi_xml(xml_bytes: bytes):
    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        raise ValueError("No pude leer el XML. ¿Seguro es XML CFDI válido?")

    # UUID
    uuid = ""
    for el in root.iter():
        if el.tag.endswith("TimbreFiscalDigital"):
            uuid = el.attrib.get("UUID", "")
            break
    if not uuid:
        raise ValueError("El XML no trae UUID (no parece CFDI timbrado).")

    # Fecha y total
    fecha = root.attrib.get("Fecha", "") or root.attrib.get("fecha", "")
    total = root.attrib.get("Total", "") or root.attrib.get("total", "") or "0"
    moneda = root.attrib.get("Moneda", "") or root.attrib.get("moneda", "") or "MXN"

    # Emisor
    emisor = ""
    for el in root.iter():
        if el.tag.endswith("Emisor"):
            emisor = el.attrib.get("Nombre", "") or el.attrib.get("Rfc", "") or ""
            break

    month = fecha[:7] if fecha else datetime.now().strftime("%Y-%m")

    try:
        total_f = float(total)
    except Exception:
        total_f = 0.0

    return {
        "uuid": uuid,
        "fecha": fecha,
        "month": month,
        "emisor": emisor,
        "total": total_f,
        "moneda": moneda
    }

# ---------------- UI ----------------
@app.get("/")
def home():
    html_path = os.path.join(BASE_DIR, "templates", "index.html")
    if not os.path.exists(html_path):
        return PlainTextResponse("No existe templates/index.html", status_code=500)
    with open(html_path, "r", encoding="utf-8") as f:
        html = f.read()
    return Response(content=html, media_type="text/html; charset=utf-8")

# ---------------- API ----------------
@app.get("/api/invoices")
def api_invoices(month: str):
    conn = db()
    cur = conn.cursor()
    rows = cur.execute("""
        SELECT uuid, fecha, emisor, total, moneda, categoria, deducible, confidence, cat_source,
               kind, nota, metodo_pago, receipt_path
        FROM invoices
        WHERE month=?
        ORDER BY fecha DESC, created_at DESC
    """, (month,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.post("/upload")
async def upload(xml: UploadFile = File(...)):
    b = await xml.read()
    data = parse_cfdi_xml(b)

    # clasificar
    cl = classify_emisor(data["emisor"])
    categoria = cl["categoria"]
    deducible = cl["deducible"]
    confidence = cl["confidence"]
    cat_source = cl["cat_source"]

    conn = db()
    cur = conn.cursor()
    now = datetime.now().isoformat(timespec="seconds")
    try:
        cur.execute("""
            INSERT INTO invoices (uuid, fecha, month, emisor, emisor_norm, total, moneda, created_at,
                                 categoria, deducible, confidence, cat_source, kind)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            data["uuid"], data["fecha"], data["month"], data["emisor"], normalize_text(data["emisor"]),
            data["total"], data["moneda"], now,
            categoria, deducible, confidence, cat_source, "cfdi"
        ))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="Este UUID ya existe (ya subiste esa factura).")
    conn.close()

    return {"ok": True, "uuid": data["uuid"]}

@app.post("/api/manual/create")
async def manual_create(
    fecha: str = Form(...),
    emisor: str = Form(...),
    total: float = Form(...),
    moneda: str = Form("MXN"),
    nota: str = Form(""),
    metodo_pago: str = Form(""),
    receipt: Optional[UploadFile] = File(None),
):
    month = (fecha or "")[:7] if fecha else datetime.now().strftime("%Y-%m")

    # clasificar por aprendizaje/reglas
    cl = classify_emisor(emisor)
    categoria = cl["categoria"]
    deducible = cl["deducible"]
    confidence = cl["confidence"]
    cat_source = cl["cat_source"]

    receipt_path = None
    receipt_mime = None
    if receipt is not None:
        rb = await receipt.read()
        if rb:
            ext = os.path.splitext(receipt.filename or "")[1].lower()
            if ext not in [".jpg", ".jpeg", ".png", ".pdf", ".heic"]:
                ext = ".bin"
            uid = f"MANUAL-{datetime.now().strftime('%Y%m%d%H%M%S')}-{abs(hash(emisor))%10000}"
            receipt_path = os.path.join(RECEIPTS_DIR, uid + ext)
            with open(receipt_path, "wb") as f:
                f.write(rb)
            receipt_mime = receipt.content_type or "application/octet-stream"
            uuid = uid
        else:
            uuid = f"MANUAL-{datetime.now().strftime('%Y%m%d%H%M%S')}-0"
    else:
        uuid = f"MANUAL-{datetime.now().strftime('%Y%m%d%H%M%S')}-0"

    now = datetime.now().isoformat(timespec="seconds")

    conn = db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO invoices (uuid, fecha, month, emisor, emisor_norm, total, moneda, created_at,
                             categoria, deducible, confidence, cat_source, kind, nota, metodo_pago,
                             receipt_path, receipt_mime)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        uuid, fecha, month, emisor, normalize_text(emisor), float(total), moneda, now,
        categoria, deducible, confidence, cat_source, "manual", nota, metodo_pago,
        receipt_path, receipt_mime
    ))
    conn.commit()
    conn.close()

    return {"ok": True, "uuid": uuid}

@app.get("/receipt/{uuid}")
def get_receipt(uuid: str):
    conn = db()
    cur = conn.cursor()
    row = cur.execute("SELECT receipt_path, receipt_mime FROM invoices WHERE uuid=?", (uuid,)).fetchone()
    conn.close()
    if not row or not row["receipt_path"]:
        raise HTTPException(status_code=404, detail="No hay comprobante para este gasto.")
    path = row["receipt_path"]
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Archivo no encontrado.")
    return FileResponse(path, media_type=row["receipt_mime"] or "application/octet-stream")

@app.post("/api/invoice/update")
def api_invoice_update(uuid: str, categoria: str, deducible: str):
    # actualiza el movimiento
    conn = db()
    cur = conn.cursor()
    row = cur.execute("SELECT emisor FROM invoices WHERE uuid=?", (uuid,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="UUID no encontrado")

    emisor = row["emisor"] or ""
    cur.execute("""
        UPDATE invoices
        SET categoria=?, deducible=?, confidence=?, cat_source=?
        WHERE uuid=?
    """, (categoria, deducible, 0.99, "manual", uuid))
    conn.commit()
    conn.close()

    # aprendizaje invisible
    learn_from_emisor(emisor, categoria, deducible)

    return {"ok": True}

@app.get("/export/{month}")
def export_csv(month: str):
    conn = db()
    cur = conn.cursor()
    rows = cur.execute("""
        SELECT uuid, fecha, emisor, total, moneda, categoria, deducible, confidence, cat_source,
               kind, nota, metodo_pago, receipt_path
        FROM invoices
        WHERE month=?
        ORDER BY fecha DESC, created_at DESC
    """, (month,)).fetchall()
    conn.close()

    path = os.path.join(BASE_DIR, f"export_{month}.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["uuid","fecha","emisor","total","moneda","categoria","deducible","confidence","source","kind","nota","metodo_pago","receipt_path"])
        for r in rows:
            w.writerow([r["uuid"], r["fecha"], r["emisor"], r["total"], r["moneda"],
                        r["categoria"], r["deducible"], r["confidence"], r["cat_source"],
                        r["kind"], r["nota"], r["metodo_pago"], r["receipt_path"]])

    return FileResponse(path, filename=os.path.basename(path), media_type="text/csv")
