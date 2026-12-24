"""
04. Statistiques : tous les chiffres cités dans la proposition, calculés à partir de la table
jointe (script 03) et des fichiers météo et marée (script 02), enregistrés dans
sorties/resultats.json. Aucun chiffre de la proposition ne doit être tapé à la main.

Deux populations sont décrites :
  - « tous »     : les 6 518 enregistrements ;
  - « retenus »  : ceux qui durent au moins DUREE_MIN_MIN minutes (25 par défaut), utilisés
                   pour les disponibilités, les descriptions et les corrélations.

Corrélations : coefficient de Pearson (linéaire) et de Spearman (rangs, moins sensible aux
valeurs extrêmes), avec le nombre d'enregistrements n où les deux variables sont présentes.
Régressions : part de la variance de la vibration expliquée (R²) par les vagues, le vent du
pont, et les deux ensemble, sur les enregistrements où les trois sont présents.
"""
import json

import numpy as np
import pandas as pd
from scipy import stats

from commun import DUREE_MIN_MIN, METEO_DIR, RESULTATS, SORTIES, TABLE_JOINTE, lire_table

VARIABLES = {   # nom dans la table : libellé
    "vibration": "Vibration (4S, transversale)",
    "Hs": "Hauteur des vagues Hs",
    "vent_pont": "Vent du pont (A1 à A5)",
    "temp_tingvoll": "Température (Tingvoll)",
    "humidite_tingvoll": "Humidité (Tingvoll)",
    "pluie_mm_h_tingvoll": "Pluie (Tingvoll)",
    "vent_station": "Vent de station",
    "vent_tingvoll": "Vent (Tingvoll)",
    "vent_kristiansund": "Vent (Kristiansund lufthavn)",
    "pression_kristiansund": "Pression (Kristiansund lufthavn)",
    "maree_cm": "Niveau d'eau (KSU)",
}


def r3(x):
    """Coefficients (corrélations, R²) : 3 décimales."""
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), 3)


def sig(x, n=4):
    """Grandeurs et pourcentages : n chiffres significatifs (0,00476 et non 0,005)."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    return float(f"{float(x):.{n}g}")


def correlation(d, a, b):
    if a not in d or b not in d:
        return None
    m = d[[a, b]].dropna()
    if len(m) < 10:
        return {"n": len(m), "pearson": None, "spearman": None}
    return {"n": len(m), "pearson": r3(stats.pearsonr(m[a], m[b])[0]),
            "spearman": r3(stats.spearmanr(m[a], m[b])[0])}


def r2(d, y, xs):
    m = d[[y] + xs].dropna()
    X = np.column_stack([np.ones(len(m))] + [m[x] for x in xs])
    coef, *_ = np.linalg.lstsq(X, m[y], rcond=None)
    res = m[y] - X @ coef
    return {"n": len(m), "r2": r3(1 - res.var() / m[y].var())}


def disponibilite(d):
    out = {v: sig(d[v].notna().mean() * 100) for v in VARIABLES if v in d}
    out["gnss"] = sig(d["gnss_disponible"].mean() * 100)
    return out


def descr(s):
    s = s.dropna()
    return {"n": len(s), "mediane": sig(s.median()), "p95": sig(s.quantile(0.95)), "max": sig(s.max())}


def completude_sources():
    """Part des heures (MET) ou des pas de 10 min (marée) présents sur février 2014 à août 2018."""
    debut, fin = pd.Timestamp("2014-02-01", tz="UTC"), pd.Timestamp("2018-09-01", tz="UTC")
    heures = int((fin - debut) / pd.Timedelta("1h"))
    out = {}
    for f in sorted(METEO_DIR.glob("meteo_*.csv")) + sorted(METEO_DIR.glob("pression_*.csv")):
        m = pd.read_csv(f)
        out[f.stem] = {c: sig(m[c].notna().sum() / heures * 100) for c in m.columns if c != "temps"}
    mar = pd.read_csv(METEO_DIR / "maree_KSU_kristiansund.csv")
    pas = int((fin - debut) / pd.Timedelta("10min"))
    out["maree_KSU"] = {"valeurs": int(mar["niveau_eau_cm"].notna().sum()), "pas_attendus": pas,
                        "pourcentage": sig(mar["niveau_eau_cm"].notna().sum() / pas * 100)}
    return out


def main():
    d = lire_table(TABLE_JOINTE)
    info = json.loads((SORTIES / "jointure_info.json").read_text(encoding="utf-8"))
    ret = d[d["duree_ok"]]
    R = {"parametres": {"duree_min_min": DUREE_MIN_MIN, "vibration": info["vibration"],
                        "source_vent_station": info["source_vent_station"]}}

    # Volumes et durées
    R["volumes"] = {
        "n_tous": len(d), "n_retenus": len(ret),
        "premier": str(d["debut"].min()), "dernier": str(d["debut"].max()),
        "heures_enregistrees_tous": sig(d["duree_s"].sum() / 3600),
        "heures_enregistrees_retenus": sig(ret["duree_s"].sum() / 3600),
        "par_annee_tous": d.groupby("annee").size().to_dict(),
        "par_annee_retenus": ret.groupby("annee").size().to_dict(),
        "par_configuration": {c: {"n_tous": int((d["configuration"] == c).sum()),
                                  "n_retenus": int((ret["configuration"] == c).sum()),
                                  "debut": str(g["debut"].min()), "fin": str(g["debut"].max())}
                              for c, g in d.groupby("configuration", sort=False)},
    }
    dm = d["duree_min"]
    R["durees"] = {"mediane_min": sig(dm.median()), "moyenne_min": sig(dm.mean()), "max_min": sig(dm.max()),
                   "pct_5min_ou_moins": sig((dm <= 5).mean() * 100),
                   "pct_environ_30min": sig(dm.between(29.5, 30.5).mean() * 100),
                   "pct_25min_ou_plus": sig((dm >= DUREE_MIN_MIN).mean() * 100),
                   "pct_heures_dans_retenus": sig(ret["duree_s"].sum() / d["duree_s"].sum() * 100),
                   "pct_suivis_immediatement": sig(((d["debut"].shift(-1) - d["fin"]).dt.total_seconds().abs() < 60).mean() * 100)}

    # Statut de la vibration et nombre de capteurs utilisés
    R["statut_vibration"] = {"tous": d["statut_vibration"].value_counts().to_dict(),
                             "retenus": ret["statut_vibration"].value_counts().to_dict()}
    R["nb_radars_valides_retenus_avec_Hs"] = ret.loc[ret["Hs"].notna(), "nb_radars_valides"].value_counts().sort_index().to_dict()
    R["nb_anemometres_valides_retenus_avec_vent"] = ret.loc[ret["vent_pont"].notna(), "nb_anemometres_valides"].value_counts().sort_index().to_dict()

    # Disponibilités
    R["disponibilite_pct"] = {"tous": disponibilite(d), "retenus": disponibilite(ret),
                              "retenus_par_configuration": {c: disponibilite(g) for c, g in ret.groupby("configuration", sort=False)}}
    R["completude_sources_pct"] = completude_sources()

    # Descriptions (enregistrements retenus)
    R["descriptions_retenus"] = {v: descr(ret[v]) for v in ["vibration", "Hs", "vent_pont", "vent_station",
                                                            "vent_tingvoll", "vent_kristiansund", "maree_cm"] if v in ret}

    # Corrélations (enregistrements retenus)
    paires = [("vibration", v) for v in VARIABLES if v != "vibration"]
    paires += [("vent_pont", "Hs"), ("vent_pont", "vent_station"), ("vent_pont", "vent_tingvoll"),
               ("vent_pont", "vent_kristiansund"), ("humidite_tingvoll", "vent_pont"), ("humidite_tingvoll", "Hs")]
    R["correlations_retenus"] = {f"{a}~{b}": correlation(ret, a, b) for a, b in paires if a in ret and b in ret}
    R["correlations_tous"] = {f"{a}~{b}": correlation(d, a, b) for a, b in paires if a in d and b in d}
    R["regressions_retenus"] = {"Hs": r2(ret, "vibration", ["Hs"]),
                                "vent_pont": r2(ret, "vibration", ["vent_pont"]),
                                "Hs+vent_pont": r2(ret, "vibration", ["Hs", "vent_pont"])}
    # restreintes aux mêmes enregistrements (les trois variables présentes)
    commun_ = ret.dropna(subset=["vibration", "Hs", "vent_pont"])
    R["regressions_memes_enregistrements"] = {k: r2(commun_, "vibration", xs) for k, xs in
                                              [("Hs", ["Hs"]), ("vent_pont", ["vent_pont"]), ("Hs+vent_pont", ["Hs", "vent_pont"])]}

    # Couverture des alertes
    def couverture(cols):
        a = ret[cols].notna().all(axis=1)
        h = ret.loc[a, "duree_s"].sum()
        return {"n": int(a.sum()),
                "pct_des_retenus": sig(a.mean() * 100),
                "pct_de_tous": sig(a.sum() / len(d) * 100),
                "pct_des_heures_enregistrees": sig(h / d["duree_s"].sum() * 100),
                "par_configuration": ret.loc[a, "configuration"].value_counts().to_dict(),
                "debut": str(ret.loc[a, "debut"].min()), "fin": str(ret.loc[a, "debut"].max())}
    R["couverture_alertes"] = {"population": f"enregistrements d'au moins {DUREE_MIN_MIN} min",
                               "vagues_seules": couverture(["vibration", "Hs"]),
                               "vagues_et_vent": couverture(["vibration", "Hs", "vent_pont"])}
    R["avertissements"] = [
        "Chaque pourcentage dépend de sa population (tous, retenus, configuration) : la citer avec n et la période.",
        "Les R² sont des ajustements sur l'échantillon ; vent et vagues sont très corrélés : ils ne séparent pas leurs effets.",
        "La dispersion de la vibration croît avec Hs : un seuil d'alerte en multiples de sigma doit en tenir compte.",
    ]

    RESULTATS.write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8", newline="\n")
    print(json.dumps(R, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
