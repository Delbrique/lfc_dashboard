# app.py — LFC Analytics (Flask + Upload + Export PDF + SQLite history)
# --------------------------------------------------------------------
# Prérequis: pip install flask pandas (et reportlab pour /export/pdf)
# Python sqlite3 est déjà inclus.
# --------------------------------------------------------------------

from flask import Flask, send_from_directory, request, redirect, url_for, send_file
from flask import render_template_string
from werkzeug.utils import secure_filename
import os, io, datetime as dt, sqlite3
import pandas as pd

# -------------------- Dossiers --------------------
ROOT       = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(ROOT, "public")
DATA_DIR   = os.path.join(ROOT, "data")
UPLOAD_DIR = os.path.join(ROOT, "uploads")
DB_PATH    = os.path.join(DATA_DIR, "lfc.db")

os.makedirs(PUBLIC_DIR, exist_ok=True)
os.makedirs(DATA_DIR,   exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

# -------------------- Flask --------------------
app = Flask(__name__, static_folder=None, template_folder=PUBLIC_DIR)
app.secret_key = "lfc-secret-key"
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024  # 20 MB
ALLOWED = {"csv","xlsx","xls"}

# -------------------- SQLite helpers --------------------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS datasets(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL,
          filename TEXT,
          uploaded_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS matches(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          dataset_id INTEGER NOT NULL,
          Date TEXT, Adversaire TEXT, Lieu TEXT,
          Buts_marques REAL, Buts_encaisses REAL,
          Tirs_cadres REAL, Possession REAL,
          FOREIGN KEY(dataset_id) REFERENCES datasets(id)
        );

        CREATE TABLE IF NOT EXISTS kpi(
          dataset_id INTEGER NOT NULL,
          scope TEXT NOT NULL,           -- global | domicile | exterieur
          key TEXT NOT NULL,
          value TEXT,
          PRIMARY KEY(dataset_id, scope, key),
          FOREIGN KEY(dataset_id) REFERENCES datasets(id)
        );

        CREATE TABLE IF NOT EXISTS insights(
          dataset_id INTEGER NOT NULL,
          scope TEXT NOT NULL,
          text TEXT,
          PRIMARY KEY(dataset_id, scope),
          FOREIGN KEY(dataset_id) REFERENCES datasets(id)
        );

        CREATE TABLE IF NOT EXISTS app_state(
          k TEXT PRIMARY KEY,
          v TEXT
        );
        """)

def set_active_dataset(dataset_id:int):
    with db() as con:
        con.execute("INSERT INTO app_state(k,v) VALUES('active_dataset', ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (str(dataset_id),))

def get_active_dataset_id():
    with db() as con:
        row = con.execute("SELECT v FROM app_state WHERE k='active_dataset'").fetchone()
        return int(row["v"]) if row else None

# -------------------- Utilitaires data --------------------
def _allowed(fname:str)->bool:
    return "." in fname and fname.rsplit(".",1)[1].lower() in ALLOWED

def _standardize_df(df: pd.DataFrame) -> pd.DataFrame:
    rename_map = {
        'Date':'Date','Adversaire':'Adversaire','Lieu':'Lieu',
        'Buts marqués':'Buts_marques','Buts_marques':'Buts_marques',
        'Buts encaissés':'Buts_encaisses','Buts_encaisses':'Buts_encaisses',
        'Possession %':'Possession','Possession':'Possession',
        'Tirs cadrés':'Tirs_cadres','Tirs_cadres':'Tirs_cadres',
        'Passes %':'Passes','Passes':'Passes'
    }
    df = df.rename(columns=rename_map)
    keep = [c for c in ['Date','Adversaire','Lieu','Buts_marques','Buts_encaisses','Possession','Tirs_cadres','Passes'] if c in df.columns]
    df = df[keep].copy()

    # types
    for c in ['Buts_marques','Buts_encaisses','Tirs_cadres','Passes','Possession']:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce')

    if 'Date' in df.columns:
        df['Date'] = pd.to_datetime(df['Date'], errors='coerce').dt.date.astype(str)

    if 'Lieu' in df.columns:
        df['Lieu'] = (df['Lieu'].astype(str).str.strip().str.lower()
                      .replace({'domicile':'domicile','exterieur':'exterieur','extérieur':'exterieur'}))

    return df

def _mean(s): 
    s=s.dropna()
    return float(s.mean()) if len(s) else 0.0

def _kpi_from_df(df: pd.DataFrame) -> dict:
    return {
        'total_buts_marques':   int(df['Buts_marques'].fillna(0).sum()) if 'Buts_marques' in df else 0,
        'total_buts_encaisses': int(df['Buts_encaisses'].fillna(0).sum()) if 'Buts_encaisses' in df else 0,
        'moy_buts_marques':     round(_mean(df['Buts_marques'])   if 'Buts_marques'   in df else 0, 2),
        'moy_buts_encaisses':   round(_mean(df['Buts_encaisses']) if 'Buts_encaisses' in df else 0, 2),
        'possession_moy_%':     round(_mean(df['Possession'])     if 'Possession'     in df else 0, 2),
        'tirs_cadres_totaux':   int(df['Tirs_cadres'].fillna(0).sum()) if 'Tirs_cadres' in df else 0,
    }

def _insight(scope:str, k:dict)->str:
    return (f"Bilan {scope} : {k['total_buts_marques']} buts marqués, "
            f"{k['total_buts_encaisses']} encaissés. Moy./match : "
            f"{k['moy_buts_marques']} / {k['moy_buts_encaisses']}. "
            f"Possession : {k['possession_moy_%']} %.")

def insert_dataset(df: pd.DataFrame, name:str, filename:str)->int:
    """Insère dataset + matches + KPI + insights en base. Retourne dataset_id."""
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with db() as con:
        cur = con.execute("INSERT INTO datasets(name, filename, uploaded_at) VALUES(?,?,?)", (name, filename, ts))
        ds_id = cur.lastrowid
        # matches
        rows = []
        for _,r in df.iterrows():
            rows.append((
                ds_id,
                r.get('Date') or None, r.get('Adversaire') or None, r.get('Lieu') or None,
                float(r.get('Buts_marques')) if pd.notna(r.get('Buts_marques')) else None,
                float(r.get('Buts_encaisses')) if pd.notna(r.get('Buts_encaisses')) else None,
                float(r.get('Tirs_cadres')) if pd.notna(r.get('Tirs_cadres')) else None,
                float(r.get('Possession')) if pd.notna(r.get('Possession')) else None,
            ))
        con.executemany("""
            INSERT INTO matches(dataset_id, Date, Adversaire, Lieu, Buts_marques, Buts_encaisses, Tirs_cadres, Possession)
            VALUES(?,?,?,?,?,?,?,?)
        """, rows)

        # KPI + insights
        def save_scope(scope, dscope):
            k = _kpi_from_df(dscope)
            for kk,vv in k.items():
                con.execute("""
                    INSERT INTO kpi(dataset_id, scope, key, value)
                    VALUES(?,?,?,?)
                    ON CONFLICT(dataset_id,scope,key) DO UPDATE SET value=excluded.value
                """, (ds_id, scope, kk, str(vv)))
            con.execute("""
                INSERT INTO insights(dataset_id, scope, text)
                VALUES(?,?,?)
                ON CONFLICT(dataset_id,scope) DO UPDATE SET text=excluded.text
            """, (ds_id, scope, _insight(scope, k)))

        save_scope("global", df)
        save_scope("domicile", df[df["Lieu"].eq("domicile")] if "Lieu" in df else df.iloc[0:0])
        save_scope("exterieur", df[df["Lieu"].eq("exterieur")] if "Lieu" in df else df.iloc[0:0])

        return ds_id

def export_dataset_files(dataset_id:int):
    """Régénère data/matches.csv + kpi_*.csv + insight_*.txt depuis la base."""
    with db() as con:
        # matches
        m = con.execute("""
            SELECT Date, Adversaire, Lieu, Buts_marques, Buts_encaisses, Tirs_cadres, Possession
            FROM matches WHERE dataset_id=? ORDER BY Date
        """, (dataset_id,)).fetchall()
        if m:
            df = pd.DataFrame(m, columns=["Date","Adversaire","Lieu","Buts_marques","Buts_encaisses","Tirs_cadres","Possession"])
            df.to_csv(os.path.join(DATA_DIR,"matches.csv"), index=False, encoding="utf-8")

        # kpi
        for scope in ("global","domicile","exterieur"):
            rows = con.execute("SELECT key,value FROM kpi WHERE dataset_id=? AND scope=?", (dataset_id, scope)).fetchall()
            with open(os.path.join(DATA_DIR, f"kpi_{scope}.csv"), "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(f"{r['key']},{r['value']}\n")
            ins = con.execute("SELECT text FROM insights WHERE dataset_id=? AND scope=?", (dataset_id, scope)).fetchone()
            with open(os.path.join(DATA_DIR, f"insight_{scope}.txt"), "w", encoding="utf-8") as f:
                f.write(ins["text"] if ins and ins["text"] else "")

# -------------------- Routes front & data --------------------
@app.route("/")
def index():
    return send_from_directory(PUBLIC_DIR, "index.html")

@app.route("/public/<path:filename>")
def public_files(filename):
    return send_from_directory(PUBLIC_DIR, filename)

@app.route("/data/<path:filename>")
def data_files(filename):
    return send_from_directory(DATA_DIR, filename)

# -------------------- Upload (stocke en base & active) --------------------
UPLOAD_HTML = """
<!doctype html><html lang="fr"><meta charset="utf-8">
<title>Importer un dataset</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<body class="p-4 bg-dark text-light">
  <div class="container" style="max-width:760px">
    <div class="d-flex justify-content-between align-items-center">
      <h3 class="mb-3">Importer un dataset CSV/XLSX</h3>
      <a class="btn btn-outline-light" href="/">Dashboard</a>
    </div>
    <form method="post" action="/upload" enctype="multipart/form-data" class="card p-3 bg-secondary">
      <input class="form-control" type="file" name="file" accept=".csv,.xlsx,.xls" required>
      <input class="form-control mt-2" type="text" name="name" placeholder="Nom du dataset (ex: PL 2024/25)" required>
      <div class="d-flex gap-2 mt-3">
        <button class="btn btn-warning" type="submit">Importer & activer</button>
        <a class="btn btn-outline-light" href="/datasets">Voir l'historique</a>
      </div>
    </form>
  </div>
</body></html>
"""

@app.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == "GET":
        return render_template_string(UPLOAD_HTML)

    f = request.files.get("file")
    name = request.form.get("name","Dataset")
    if not f or not _allowed(f.filename):
        return "Format non supporté (csv/xlsx/xls)", 400

    ext = f.filename.rsplit(".",1)[1].lower()
    tmp = os.path.join(UPLOAD_DIR, secure_filename(f"upload_{dt.datetime.now().timestamp()}.{ext}"))
    f.save(tmp)

    # lecture fichier
    try:
        if ext == "csv":
            # essaie encodages courants
            last=None
            for enc in ("utf-8","cp1252","latin-1"):
                try:
                    df_raw = pd.read_csv(tmp, encoding=enc)
                    break
                except Exception as e:
                    last=e; df_raw=None
            if df_raw is None:
                os.remove(tmp)
                return f"Impossible de lire le CSV ({last})", 400
        else:
            df_raw = pd.read_excel(tmp)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

    df = _standardize_df(df_raw)
    if df.empty:
        return "Aucune ligne valide après normalisation", 400

    # insère en base
    ds_id = insert_dataset(df, name=name, filename=f.filename)
    # active ce dataset et régénère les fichiers pour le front
    set_active_dataset(ds_id)
    export_dataset_files(ds_id)

    return redirect(url_for("datasets"))

# -------------------- Historique / Activation --------------------
DATASETS_HTML = """
<!doctype html><html lang="fr"><meta charset="utf-8">
<title>Datasets — LFC Analytics</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<body class="p-4 bg-dark text-light">
  <div class="container" style="max-width:1000px">
    <div class="d-flex justify-content-between align-items-center">
      <h3 class="mb-3">Datasets importés</h3>
      <div>
        <a class="btn btn-outline-light me-2" href="/">Dashboard</a>
        <a class="btn btn-warning" href="/upload">Importer</a>
      </div>
    </div>
    <table class="table table-dark table-striped align-middle">
      <thead><tr>
        <th>ID</th><th>Nom</th><th>Fichier</th><th>Importé le</th><th># Matchs</th><th>Actif ?</th><th></th>
      </tr></thead>
      <tbody>
      {% for d in rows %}
        <tr>
          <td>{{d.id}}</td>
          <td>{{d.name}}</td>
          <td>{{d.filename or "-"}}</td>
          <td>{{d.uploaded_at}}</td>
          <td>{{d.n_matches}}</td>
          <td>{% if d.id == active_id %}<span class="badge bg-success">Actif</span>{% else %}-{% endif %}</td>
          <td>
            {% if d.id != active_id %}
              <a class="btn btn-sm btn-primary" href="/datasets/activate/{{d.id}}">Activer</a>
            {% else %}
              <span class="text-muted">—</span>
            {% endif %}
          </td>
        </tr>
      {% endfor %}
      </tbody>
    </table>
  </div>
</body></html>
"""
# === API saisons (datasets) ===
from flask import jsonify, request

@app.route("/api/datasets", methods=["GET"])
def api_list_datasets():
    """Liste des datasets (id, name, uploaded_at, n_matches, is_active)."""
    active = get_active_dataset_id()
    with db() as con:
        rows = con.execute("""
          SELECT d.id, d.name, d.uploaded_at, COUNT(m.id) as n_matches
          FROM datasets d
          LEFT JOIN matches m ON m.dataset_id = d.id
          GROUP BY d.id
          ORDER BY d.id DESC
        """).fetchall()
    payload = [{
        "id": r["id"],
        "name": r["name"],
        "uploaded_at": r["uploaded_at"],
        "n_matches": r["n_matches"],
        "is_active": (r["id"] == active)
    } for r in rows]
    return jsonify(payload), 200

@app.route("/api/datasets/activate", methods=["POST"])
def api_activate_dataset():
    """Active un dataset via JSON: { "id": <int> } et régénère les fichiers /data."""
    data = request.get_json(silent=True) or {}
    ds_id = int(data.get("id", 0))
    if ds_id <= 0:
        return jsonify({"ok": False, "error": "id manquant"}), 400

    # vérifie l'existence
    with db() as con:
        row = con.execute("SELECT 1 FROM datasets WHERE id=?", (ds_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "dataset introuvable"}), 404

    set_active_dataset(ds_id)
    export_dataset_files(ds_id)
    return jsonify({"ok": True}), 200

@app.route("/datasets")
def datasets():
    active = get_active_dataset_id()
    with db() as con:
        rows = con.execute("""
          SELECT d.*, COUNT(m.id) as n_matches
          FROM datasets d
          LEFT JOIN matches m ON m.dataset_id = d.id
          GROUP BY d.id
          ORDER BY d.id DESC
        """).fetchall()
    return render_template_string(DATASETS_HTML, rows=rows, active_id=active)

@app.route("/datasets/activate/<int:ds_id>")
def datasets_activate(ds_id:int):
    # s'assure que l'id existe
    with db() as con:
        ex = con.execute("SELECT 1 FROM datasets WHERE id=?", (ds_id,)).fetchone()
        if not ex:
            return "Dataset introuvable", 404
    set_active_dataset(ds_id)
    export_dataset_files(ds_id)
    return redirect(url_for("datasets"))

# -------------------- Export PDF (identique au précédent) --------------------
@app.route("/export/pdf")
def export_pdf():
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfgen import canvas
        from reportlab.lib import colors
    except Exception:
        return ("Module manquant : installe 'reportlab' → "
                "`python -m pip install reportlab`"), 500

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4

    c.setFont("Helvetica-Bold", 16)
    c.drawString(40, H-40, "Liverpool FC — Rapport Analytique")
    c.setFont("Helvetica", 10)
    c.setFillColor(colors.gray)
    c.drawString(40, H-55, dt.datetime.now().strftime("Généré le %d/%m/%Y %H:%M"))
    c.setFillColor(colors.black)
    y = H-80

    def read_kpi_csv(path):
        out={}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    if "," in line:
                        k,v = line.strip().split(",",1); out[k]=v
        return out

    k = read_kpi_csv(os.path.join(DATA_DIR,"kpi_global.csv"))
    c.setFont("Helvetica-Bold", 12); c.drawString(40,y,"KPI (Global)"); y-=14
    c.setFont("Helvetica",10)
    for s in [
        f"Total buts marqués : {k.get('total_buts_marques','--')}",
        f"Total buts encaissés : {k.get('total_buts_encaisses','--')}",
        f"Moy./match (pour / contre) : {k.get('moy_buts_marques','--')} / {k.get('moy_buts_encaisses','--')}",
        f"Possession moyenne : {k.get('possession_moy_%','--')} %",
        f"Tirs cadrés (total) : {k.get('tirs_cadres_totaux','--')}",
    ]:
        c.drawString(40,y,s); y-=12
    y-=10

    def add_img(fname, x, y, w):
        path = os.path.join(DATA_DIR, fname)
        if os.path.exists(path):
            img = ImageReader(path)
            iw, ih = img.getSize()
            h = w * ih / iw
            c.drawImage(img, x, y-h, width=w, height=h, preserveAspectRatio=True, mask='auto')
            return h+12
        return 0

    y2 = y
    y2 -= add_img("01_repartition_resultats.png", 40, y2, 240)
    y2 -= add_img("02_domicile_exterieur_buts.png", 300, y, 240)

    c.showPage()
    y = H-50
    c.setFont("Helvetica-Bold", 12); c.drawString(40, y, "Chronologie & Par adversaire"); y-=16
    y -= add_img("04_timeseries_buts_marques.png", 40, y, 500)
    y -= add_img("03_adv_attack_defense.png", 40, y, 500)

    c.save(); buf.seek(0)
    return send_file(buf, as_attachment=True, download_name="rapport_lfc.pdf", mimetype="application/pdf")

# -------------------- Main --------------------
if __name__ == "__main__":
    init_db()
    # Si aucune activation encore, activer le dernier dataset existant (facultatif)
    if get_active_dataset_id() is None:
        with db() as con:
            row = con.execute("SELECT id FROM datasets ORDER BY id DESC LIMIT 1").fetchone()
            if row:
                set_active_dataset(row["id"])
                export_dataset_files(row["id"])
    app.run(host="0.0.0.0", port=8000, debug=True)
