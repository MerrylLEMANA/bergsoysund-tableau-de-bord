"""
03. Jointure : ajoute à chaque enregistrement du pont la météo (MET Norway) et la marée
(Kartverket), puis calcule les variables dérivées utilisées dans l'analyse et le tableau de bord.

Entrées : sorties/bergsoysund_enregistrements.csv (script 01) et donnees/meteo_maree/ (script 02).
Sortie  : sorties/bergsoysund_jointe.csv (une ligne par enregistrement) et sorties/jointure_info.json.

Variables dérivées (toutes par enregistrement) :
  vibration   écart-type de l'accélération (m/s²) du capteur et de l'axe choisis dans commun.py
              (par défaut 4S, axe y : transversal horizontal, au milieu du pont). Le capteur 4S
              est présent dans toutes les configurations, ce qui rend la série comparable dans le temps.
  vent_pont   moyenne des vitesses moyennes des anémomètres A1 à A5 (m/s). A0, capteur provisoire
              sous le tablier, est exclu (il n'a d'ailleurs aucune statistique dans le fichier).
  dir_pont    direction moyenne du vent sur le pont (degrés), moyenne vectorielle de A1 à A5
              pondérée par la vitesse de chaque anémomètre.
  Hs          hauteur significative approchée des vagues : 4 fois la moyenne des écarts-types de la
              distance radar-eau des radars actifs (W1 à W6, ou W1b à W6b après le 31 mai 2017).
              Approximation de Hm0 = 4 racine(m0) ; elle inclut le faible mouvement vertical du pont.
  duree_ok    vrai si l'enregistrement dure au moins DUREE_MIN_MIN minutes (25 par défaut).
  configuration  période de l'article NTNU (table 3) dans laquelle tombe le début de
              l'enregistrement. Ce n'est pas la liste des capteurs présents : par exemple, les
              enregistrements « Basic » du 8 au 14 décembre 2014 n'ont encore ni vent ni vagues.
              Les colonnes nb_* donnent les capteurs réellement présents.

Une valeur manquante ne signifie pas forcément une mauvaise qualité : voir la colonne
statut_vibration et la table de qualité (motifs décrits dans le script 01).

Règles de jointure (tout est en UTC) :
  - valeurs horaires ponctuelles (température, humidité, vent, pression) : l'heure la plus proche
    du milieu réel de l'enregistrement (début + durée / 2), à 30 min près ;
  - pluie (cumul de l'heure écoulée, horodaté à la fin de l'heure) : intensité moyenne en mm/h
    sur toutes les heures qui chevauchent l'enregistrement (colonne pluie_nb_heures) ; manquante
    si l'une de ces heures manque ;
  - marée (10 min) : moyenne des valeurs comprises entre le début et la fin de l'enregistrement ;
    pour un enregistrement trop court, la valeur la plus proche du milieu, à 10 min près.
"""
import json
import warnings

import numpy as np
import pandas as pd

from commun import (ANEMOMETRES_PONT, DUREE_MIN_MIN, METEO_DIR, RADARS, RADARS_B, SORTIES,
                    STATION_VENT, TABLE_ENREG, TABLE_JOINTE, VIBRATION, en_utc_ns, lire_table)

FICHIERS = {
    "SN64510": "meteo_SN64510_tingvoll.csv",
    "SN64330": "meteo_SN64330_kristiansund_lufthavn.csv",
}
ANCIEN_PRESSION = "pression_SN64330_kristiansund_lufthavn.csv"   # ancien fichier (pression seule)
NOMS = {"air_temperature": "temp", "relative_humidity": "humidite",
        "sum(precipitation_amount PT1H)": "pluie_mm_h", "wind_speed": "vent",
        "wind_from_direction": "dir", "surface_air_pressure": "pression"}
SUFFIXE = {"SN64510": "tingvoll", "SN64330": "kristiansund"}


def lire_station(code):
    chemin = METEO_DIR / FICHIERS[code]
    if not chemin.exists() and code == "SN64330" and (METEO_DIR / ANCIEN_PRESSION).exists():
        chemin = METEO_DIR / ANCIEN_PRESSION
    if not chemin.exists():
        return None
    df = pd.read_csv(chemin)
    df["temps"] = en_utc_ns(pd.to_datetime(df["temps"], utc=True, format="ISO8601"))
    df = df.set_index("temps").sort_index()
    df.columns = [f"{NOMS.get(c, c)}_{SUFFIXE[code]}" for c in df.columns]
    return df


def joindre_proche(base, serie, tolerance):
    """Valeur la plus proche du milieu de chaque enregistrement."""
    s = serie.dropna().reset_index()
    s.columns = ["temps", "v"]
    m = pd.merge_asof(base[["milieu"]].reset_index().sort_values("milieu"), s,
                      left_on="milieu", right_on="temps", direction="nearest", tolerance=tolerance)
    return m.set_index("index")["v"].reindex(base.index)


def direction_moyenne(deg, vitesse):
    """Direction moyenne vectorielle : chaque anémomètre pèse selon sa vitesse moyenne."""
    r = np.deg2rad(deg)
    s = np.nansum(vitesse * np.sin(r), axis=1)
    c = np.nansum(vitesse * np.cos(r), axis=1)
    v = np.mod(np.rad2deg(np.arctan2(s, c)), 360.0)
    return np.where(v >= 360.0, 0.0, v)


def pluie_moyenne(st_col, debut, fin):
    """Intensité moyenne de pluie (mm/h) sur les heures qui chevauchent l'enregistrement, et
    nombre de ces heures. Chaque valeur MET est le cumul de l'heure qui se termine à son
    horodatage T, soit l'intervalle ]T - 1 h, T]. Les heures retenues vont de floor(début) + 1 h
    à ceil(fin). Si une seule de ces heures manque, la pluie est laissée manquante : une moyenne
    sur une partie des heures ne représenterait pas tout l'enregistrement."""
    grille = pd.date_range(st_col.index.min().floor("h"), st_col.index.max().ceil("h"), freq="h")
    v = st_col.reindex(grille)
    cs = np.concatenate([[0.0], np.cumsum(v.fillna(0).to_numpy())])
    cn = np.concatenate([[0], np.cumsum(v.notna().to_numpy())])
    t0 = grille[0]
    i0 = ((debut.dt.floor("h") + pd.Timedelta("1h") - t0) / pd.Timedelta("1h")).astype(int).clip(0, len(grille))
    i1 = ((fin.dt.ceil("h") - t0) / pd.Timedelta("1h")).astype(int).clip(-1, len(grille) - 1) + 1
    i1 = np.maximum(i1, i0)
    n = cn[i1] - cn[i0]          # heures présentes
    n_attendu = i1 - i0          # heures chevauchées
    with np.errstate(invalid="ignore", divide="ignore"):
        moy = np.where((n > 0) & (n == n_attendu), (cs[i1] - cs[i0]) / np.maximum(n, 1), np.nan)
    return moy, n_attendu


def main():
    # Ajouter des colonnes une à une déclenche sous pandas 3 un avertissement de performance sans
    # conséquence sur les résultats ; la table est recopiée en bloc à la fin.
    warnings.filterwarnings("ignore", category=pd.errors.PerformanceWarning)
    d = lire_table(TABLE_ENREG)
    info = {}

    # Variables dérivées du pont
    d["vibration"] = d[VIBRATION]
    U = d[[f"vent_{a}_U_moy" for a in ANEMOMETRES_PONT]]
    d["vent_pont"] = U.mean(axis=1)
    d["nb_anemometres_valides"] = U.notna().sum(axis=1)
    d["dir_pont"] = direction_moyenne(d[[f"vent_{a}_dir_moy" for a in ANEMOMETRES_PONT]].to_numpy(), U.to_numpy())
    d.loc[d["vent_pont"].isna(), "dir_pont"] = np.nan
    std_w = d[[f"vague_{w}_h_std" for w in RADARS]]
    std_wb = d[[f"vague_{w}_h_std" for w in RADARS_B]]
    alt = d["configuration"].eq("Alternative")
    d["Hs"] = np.where(alt, 4 * std_wb.mean(axis=1), 4 * std_w.mean(axis=1))
    d["nb_radars_valides"] = np.where(alt, std_wb.notna().sum(axis=1), std_w.notna().sum(axis=1))
    d["gnss_disponible"] = d[["gnss_x_std", "gnss_y_std", "gnss_z_std"]].notna().any(axis=1)
    d["duree_ok"] = d["duree_min"] >= DUREE_MIN_MIN

    # Météo
    for code in ("SN64510", "SN64330"):
        st = lire_station(code)
        if st is None:
            print(f"Attention : aucune donnée pour {code}")
            continue
        for col in st.columns:
            if col.startswith("pluie"):
                d[col], d["pluie_nb_heures"] = pluie_moyenne(st[col], d["debut"], d["fin"])
            else:
                d[col] = joindre_proche(d, st[col], pd.Timedelta("30min"))
        info[f"colonnes_{code}"] = list(st.columns)

    # Vent « de station » : station choisie dans commun.py, sinon repli sur l'autre
    choix = SUFFIXE[STATION_VENT]
    autre = [v for k, v in SUFFIXE.items() if k != STATION_VENT][0]
    if f"vent_{choix}" in d:
        source = STATION_VENT
    else:
        choix, source = autre, [k for k in SUFFIXE if k != STATION_VENT][0]
        print(f"Attention : pas de vent pour {STATION_VENT} ; le vent de station vient de {source}. "
              "Lancez le script 02 pour télécharger le vent de Kristiansund lufthavn.")
    d["vent_station"] = d[f"vent_{choix}"]
    d["dir_station"] = d[f"dir_{choix}"]
    info["source_vent_station"] = source

    # Marée : moyenne sur la durée de l'enregistrement
    mar = pd.read_csv(METEO_DIR / "maree_KSU_kristiansund.csv")
    mar["temps"] = en_utc_ns(pd.to_datetime(mar["temps"], utc=True, format="ISO8601"))
    mar = mar.dropna().sort_values("temps")
    t = mar["temps"].to_numpy()
    cs = np.concatenate([[0.0], np.cumsum(mar["niveau_eau_cm"].to_numpy())])
    i0 = np.searchsorted(t, d["debut"].to_numpy(), side="left")
    i1 = np.searchsorted(t, d["fin"].to_numpy(), side="right")
    n = i1 - i0
    with np.errstate(invalid="ignore", divide="ignore"):
        moy = np.where(n > 0, (cs[i1] - cs[i0]) / np.maximum(n, 1), np.nan)
    proche = joindre_proche(d, mar.set_index("temps")["niveau_eau_cm"], pd.Timedelta("10min")).to_numpy()
    d["maree_cm"] = np.where(n > 0, moy, proche)
    info["maree_moyennee_sur_enregistrement"] = int((n > 0).sum())
    info["maree_valeur_la_plus_proche"] = int(((n == 0) & ~np.isnan(proche)).sum())

    d = d.copy()
    d.to_csv(TABLE_JOINTE, index=False, float_format="%.7g", lineterminator="\n")
    info.update({"n_enregistrements": len(d), "n_duree_ok": int(d["duree_ok"].sum()),
                 "vibration": VIBRATION, "duree_min_min": DUREE_MIN_MIN})
    (SORTIES / "jointure_info.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(f"{len(d)} enregistrements joints -> {TABLE_JOINTE.name}")
    print(json.dumps(info, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
