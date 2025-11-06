# make_kpis.py
# Génère les KPI (global/home/away) + les fichiers insights pour l'app Flask

import os
import sys
import math
import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")

# Fichiers d'entrée possibles (on prend le premier trouvé)
CANDIDATES = [
    os.path.join(ROOT, "Liverpool_FC_Dataset_clean.xlsx"),
    os.path.join(ROOT, "Liverpool_FC_Dataset.xlsx"),
    os.path.join(ROOT, "Liverpool_FC_Dataset_clean.csv"),
    os.path.join(ROOT, "Liverpool_FC_Dataset.csv"),
]

# Colonnes attendues (insensibles à la casse et aux accents minimes)
COLMAP = {
    "buts_marques": ["buts marqués", "buts_marques", "goals_for", "butsmarques"],
    "buts_encaisses": ["buts encaissés", "buts_encaisse", "buts_encaissés", "goals_against", "butsencaisses"],
    "lieu": ["lieu", "home_away", "venue"],
    "tirs_cadres": ["tirs cadrés", "tirs_cadres", "shots_on_target"],
    "possession": ["possession %", "possession", "possession_pct", "possession%"],
}

def _norm(s):
    if not isinstance(s, str): return ""
    return s.strip().lower().replace("é","e").replace("è","e").replace("ê","e").replace("à","a").replace("%","").replace("_"," ").replace("-"," ")

def _find_col(df, aliases):
    cols = { _norm(c): c for c in df.columns }
    for a in aliases:
        n = _norm(a)
        for k, src in cols.items():
            if n == k:
                return src
    # try partial
    for a in aliases:
        n = _norm(a)
        for k, src in cols.items():
            if n in k or k in n:
                return src
    return None

def load_dataset():
    """Essaie de charger un dataset et de retourner un DataFrame normalisé.
       Si rien n'est dispo, renvoie None -> on basculera en placeholders."""
    path = None
    for p in CANDIDATES:
        if os.path.exists(p):
            path = p
            break
    if not path:
        return None, None

    try:
        if path.lower().endswith(".xlsx"):
            df = pd.read_excel(path)
        else:
            # encodages alternatifs
            for enc in ("utf-8", "latin-1", "cp1252"):
                try:
                    df = pd.read_csv(path, encoding=enc)
                    break
                except Exception:
                    df = None
            if df is None:
                return None, None
    except Exception:
        return None, None

    # Mapping des colonnes
    cm = {}
    for key, aliases in COLMAP.items():
        col = _find_col(df, aliases)
        cm[key] = col

    # Vérifie si on a au moins buts marqués / encaissés
    if not cm["buts_marques"] or not cm["buts_encaisses"]:
        return None, None

    # Nettoyage "lieu"
    if cm["lieu"]:
        df["_lieu"] = df[cm["lieu"]].astype(str).str.lower().replace({
            "domicile": "domicile",
            "home": "domicile",
            "exterieur": "exterieur",
            "extérieur": "exterieur",
            "away": "exterieur"
        })
    else:
        df["_lieu"] = "global"

    # champs numériques
    def to_num(s):
        try:
            return float(str(s).replace(",", "."))
        except:
            return math.nan

    df["_gf"] = df[cm["buts_marques"]].apply(to_num)
    df["_ga"] = df[cm["buts_encaisses"]].apply(to_num)

    if cm["tirs_cadres"]:
        df["_sot"] = df[cm["tirs_cadres"]].apply(to_num)
    else:
        df["_sot"] = math.nan

    if cm["possession"]:
        df["_pos"] = df[cm["possession"]].apply(to_num)
    else:
        df["_pos"] = math.nan

    return df, path

def kpi_from_df(df):
    """Retourne un dict KPI à partir d'un df filtré"""
    tot_gf = int(pd.Series(df["_gf"]).sum(skipna=True))
    tot_ga = int(pd.Series(df["_ga"]).sum(skipna=True))
    n = len(df.index) if len(df.index) > 0 else 1
    moy_gf = round(pd.Series(df["_gf"]).mean(skipna=True), 2)
    moy_ga = round(pd.Series(df["_ga"]).mean(skipna=True), 2)
    pos_moy = round(pd.Series(df["_pos"]).mean(skipna=True), 1) if not pd.isna(df["_pos"]).all() else ""
    sot_tot = int(pd.Series(df["_sot"]).sum(skipna=True)) if not pd.isna(df["_sot"]).all() else ""

    return {
        "total_buts_marques": str(tot_gf),
        "moy_buts_marques": str(moy_gf),
        "total_buts_encaisses": str(tot_ga),
        "moy_buts_encaisses": str(moy_ga),
        "possession_moy_%": str(pos_moy) if pos_moy != "" else "",
        "tirs_cadres_totaux": str(sot_tot) if sot_tot != "" else "",
        "nb_matchs": str(n),
    }

def save_kpi_csv(path, k):
    with open(path, "w", encoding="utf-8") as f:
        for key, val in k.items():
            f.write(f"{key},{val}\n")

def make_insight(name, k):
    gf = k["total_buts_marques"]; ga = k["total_buts_encaisses"]
    moy = k["moy_buts_marques"]; pos = k["possession_moy_%"] or "?"
    return (
        f"[{name}] Bilan : {gf} buts marqués, {ga} encaissés. "
        f"Moyenne offensive {moy} buts/match, possession moyenne {pos}%. "
        f"Objectif : maintenir l’efficacité et réduire les pics d’encaissés."
    )

def main():
    os.makedirs(DATA_DIR, exist_ok=True)

    df, src = load_dataset()
    if df is None:
        # ---- PLACEHOLDERS pour te permettre d'afficher l'app maintenant ----
        k_global = {
            "total_buts_marques": "96",
            "moy_buts_marques": "3.38",
            "total_buts_encaisses": "50",
            "moy_buts_encaisses": "1.76",
            "possession_moy_%": "54.8",
            "tirs_cadres_totaux": "124",
            "nb_matchs": "20",
        }
        # hypothèses simple pour découpage home/away
        k_home = {
            "total_buts_marques": "56",
            "moy_buts_marques": "3.73",
            "total_buts_encaisses": "20",
            "moy_buts_encaisses": "1.33",
            "possession_moy_%": "56.0",
            "tirs_cadres_totaux": "70",
            "nb_matchs": "15",
        }
        k_away = {
            "total_buts_marques": "40",
            "moy_buts_marques": "2.67",
            "total_buts_encaisses": "30",
            "moy_buts_encaisses": "2.00",
            "possession_moy_%": "53.0",
            "tirs_cadres_totaux": "54",
            "nb_matchs": "15",
        }
        placeholder = True
        src_msg = "PLACEHOLDER (dataset non trouvé)"
    else:
        # ---- Calculs réels depuis le dataset ----
        k_global = kpi_from_df(df)
        k_home   = kpi_from_df(df[df["_lieu"]=="domicile"])
        k_away   = kpi_from_df(df[df["_lieu"]=="exterieur"])
        placeholder = False
        src_msg = f"OK (source: {os.path.basename(src)})"

    # Sauvegarde CSV
    save_kpi_csv(os.path.join(DATA_DIR, "kpi_global.csv"), k_global)
    save_kpi_csv(os.path.join(DATA_DIR, "kpi_domicile.csv"), k_home)
    save_kpi_csv(os.path.join(DATA_DIR, "kpi_exterieur.csv"), k_away)

    # Insights
    with open(os.path.join(DATA_DIR, "insight_global.txt"), "w", encoding="utf-8") as f:
        f.write(make_insight("Global", k_global))
    with open(os.path.join(DATA_DIR, "insight_domicile.txt"), "w", encoding="utf-8") as f:
        f.write(make_insight("Domicile", k_home))
    with open(os.path.join(DATA_DIR, "insight_exterieur.txt"), "w", encoding="utf-8") as f:
        f.write(make_insight("Exterieur", k_away))

    print("KPI générés ->", DATA_DIR)
    print("Source :", src_msg)
    if placeholder:
        print("Astuce : place ton dataset (ex: Liverpool_FC_Dataset_clean.xlsx) à la racine du projet puis relance ce script.")

if __name__ == "__main__":
    main()
