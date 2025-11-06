# make_series.py  (à mettre à la racine du projet)
import os, math, pandas as pd, numpy as np
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)

CAND = [
    os.path.join(ROOT,"Liverpool_FC_Dataset_clean.xlsx"),
    os.path.join(ROOT,"Liverpool_FC_Dataset.xlsx"),
    os.path.join(ROOT,"Liverpool_FC_Dataset_clean.csv"),
    os.path.join(ROOT,"Liverpool_FC_Dataset.csv"),
]

def norm(s): 
    return str(s).strip().lower().replace("é","e").replace("è","e").replace("ê","e")

def first_col(df, names):
    cols = {norm(c):c for c in df.columns}
    for n in names:
        n=norm(n)
        if n in cols: return cols[n]
    for n in names:
        n=norm(n)
        for k,src in cols.items():
            if n in k or k in n: return src
    return None

def to_num(x):
    try: return float(str(x).replace(",","."))
    except: return math.nan

path = None
for p in CAND:
    if os.path.exists(p): path = p; break

if path:
    if path.endswith(".xlsx"):
        df = pd.read_excel(path)
    else:
        for enc in ("utf-8","cp1252","latin-1"):
            try:
                df = pd.read_csv(path, encoding=enc); break
            except: df=None
    if df is None:
        path=None

if path:
    cm = {
      "id": first_col(df, ["matchid","id"]),
      "date": first_col(df, ["date"]),
      "lieu": first_col(df, ["lieu","home_away","venue"]),
      "adv": first_col(df, ["adversaire","opponent","team"]),
      "gf": first_col(df, ["buts marqués","buts_marques","goals_for"]),
      "ga": first_col(df, ["buts encaissés","buts_encaisse","goals_against"]),
      "sot": first_col(df, ["tirs cadrés","tirs_cadres","shots_on_target"]),
      "pos": first_col(df, ["possession %","possession","possession_pct"]),
    }
    out = pd.DataFrame()
    out["MatchID"] = df[cm["id"]] if cm["id"] else range(1,len(df)+1)
    out["Date"] = pd.to_datetime(df[cm["date"]] if cm["date"] else pd.date_range("2025-01-01", periods=len(df)))
    # lieu
    if cm["lieu"]:
        lieu = df[cm["lieu"]].astype(str).str.lower().replace({"home":"domicile","away":"exterieur","extérieur":"exterieur"})
    else:
        lieu = "domicile"
    out["Lieu"] = lieu
    out["Adversaire"] = df[cm["adv"]] if cm["adv"] else "N/A"
    out["Buts_marques"]  = df[cm["gf"]].map(to_num)
    out["Buts_encaisses"]= df[cm["ga"]].map(to_num)
    out["Tirs_cadres"]   = df[cm["sot"]].map(to_num) if cm["sot"] else np.nan
    out["Possession"]    = df[cm["pos"]].map(to_num) if cm["pos"] else np.nan
else:
    # fallback synthétique (20 matchs)
    import numpy as np
    n=20
    out = pd.DataFrame({
        "MatchID": range(1,n+1),
        "Date": pd.date_range("2025-01-12", periods=n, freq="7D"),
        "Lieu": np.where(np.arange(n)%2==0, "domicile","exterieur"),
        "Adversaire": ["Team"+str(i%10+1) for i in range(n)],
        "Buts_marques": [2,1,3,0,4,2,3,2,5,1,1,4,2,3,2,1,0,4,1,2],
        "Buts_encaisses":[1,0,1,1,1,2,0,1,1,1,0,1,2,0,1,0,1,3,1,1],
        "Tirs_cadres":[6,4,8,3,9,5,5,6,11,4,5,10,4,8,5,4,6,10,6,6],
        "Possession":[52,48,55,47,62,51,58,54,63,49,60,56,61,50,64,57,59,51,46,54]
    })

out = out.sort_values("Date")
out["Date"] = out["Date"].dt.strftime("%Y-%m-%d")
out.to_csv(os.path.join(DATA,"matches.csv"), index=False, encoding="utf-8")
print("matches.csv généré dans", DATA)
