"""
05. Figure d'analyse exploratoire (figure 1 de la proposition), à partir de la table jointe
(script 03) et des paramètres de commun.py. Écrit sorties/figures/fig_aed_berg.png.

  (a) heures enregistrées par trimestre, empilées par configuration de capteurs : tous les
      trimestres de 2014 à 2018 sont affichés, y compris ceux sans enregistrement ;
  (b) vibration selon la hauteur des vagues, enregistrements retenus (au moins 25 min) ;
  (c) part des enregistrements retenus où chaque variable est présente, par source.
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Patch

from commun import DUREE_MIN_MIN, FIGURES, RESULTATS, TABLE_JOINTE, lire_table, preparer_dossiers

# Couleurs lisibles pour les daltoniens (palette Okabe et Ito)
COUL_CONFIG = {"Preliminary": "#E69F00", "Basic": "#56B4E9", "Main": "#0072B2", "Alternative": "#009E73"}
COUL_SOURCE = {"Pont (NTNU)": "#0072B2", "MET Norway": "#E69F00", "Kartverket": "#009E73"}
NOM_STATION = {"SN64330": "Kristiansund", "SN64510": "Tingvoll"}


def main():
    preparer_dossiers()
    d = lire_table(TABLE_JOINTE)
    R = json.loads(RESULTATS.read_text(encoding="utf-8"))
    ret = d[d["duree_ok"]]
    plt.rcParams.update({"font.size": 7.5, "font.family": "DejaVu Sans", "axes.linewidth": 0.6})
    fig, ax = plt.subplots(1, 3, figsize=(7.4, 2.55), gridspec_kw={"width_ratios": [1.25, 1.05, 1.0]},
                           layout="constrained")

    # (a) heures par trimestre et par configuration
    a = ax[0]
    tous_trim = pd.period_range("2014Q1", "2018Q3", freq="Q").astype(str)
    h = (d.groupby(["trimestre", "configuration"])["duree_s"].sum() / 3600).unstack(fill_value=0)
    h = h.reindex(tous_trim, fill_value=0)
    bas = pd.Series(0.0, index=h.index)
    for c, col in COUL_CONFIG.items():
        if c in h:
            a.bar(range(len(h)), h[c], bottom=bas, color=col, width=0.85, label=c)
            bas += h[c]
    a.set_xticks([i for i, t in enumerate(h.index) if t.endswith("Q1")])
    a.set_xticklabels([t[:4] for t in h.index if t.endswith("Q1")])
    a.set_ylabel("Heures enregistrées")
    a.set_ylim(0, bas.max() * 1.08)
    a.set_title("(a) Heures enregistrées par trimestre", fontsize=7.5)
    a.legend(fontsize=6, frameon=False, title="Configuration", title_fontsize=6, loc="upper right")

    # (b) vibration selon Hs
    b = ax[1]
    m = ret.dropna(subset=["Hs", "vibration"])
    for c, col in COUL_CONFIG.items():
        g = m[m["configuration"] == c]
        if len(g):
            b.scatter(g["Hs"], g["vibration"], s=2, color=col, alpha=0.6, lw=0)
    corr = R["correlations_retenus"]["vibration~Hs"]
    b.set_xlabel("Hauteur des vagues Hs approchée (m)")
    b.set_ylabel("Vibration 4S transversale (m/s²)")
    b.set_title(f"(b) Vibration selon les vagues (n = {len(m):,})".replace(",", "\u202f"), fontsize=7.5)
    b.text(0.04, 0.95, f"r = {corr['pearson']:.2f}".replace(".", ","), transform=b.transAxes, va="top", fontsize=6.5)

    # (c) disponibilité parmi les enregistrements retenus
    c = ax[2]
    dispo = R["disponibilite_pct"]["retenus"]
    st = NOM_STATION.get(R["parametres"]["source_vent_station"], "station")
    lignes = [("Vibration", dispo["vibration"], "Pont (NTNU)"), ("Vagues (Hs)", dispo["Hs"], "Pont (NTNU)"),
              ("Vent du pont", dispo["vent_pont"], "Pont (NTNU)"), ("GNSS", dispo["gnss"], "Pont (NTNU)"),
              ("Température", dispo["temp_tingvoll"], "MET Norway"), ("Humidité", dispo["humidite_tingvoll"], "MET Norway"),
              ("Pluie", dispo["pluie_mm_h_tingvoll"], "MET Norway"), (f"Vent ({st})", dispo["vent_station"], "MET Norway"),
              ("Pression", dispo["pression_kristiansund"], "MET Norway"), ("Niveau d'eau", dispo["maree_cm"], "Kartverket")]
    noms, vals, src = zip(*lignes)
    c.barh(noms, vals, color=[COUL_SOURCE[s] for s in src], height=0.7)
    c.invert_yaxis()
    c.set_xlim(0, 118)
    for i, v in enumerate(vals):
        c.text(v + 1.5, i, f"{v:.0f}", va="center", fontsize=5.8)
    c.set_xlabel("% des enregistrements retenus")
    c.set_title("(c) Variables présentes", fontsize=7.5)
    c.tick_params(axis="y", labelsize=6.3)
    c.legend(handles=[Patch(color=v, label=k) for k, v in COUL_SOURCE.items()], fontsize=5.8, frameon=False,
             loc="upper center", bbox_to_anchor=(0.35, -0.2), ncol=3, handlelength=1, columnspacing=0.8)
    for x in ax:
        x.spines[["top", "right"]].set_visible(False)

    sortie = FIGURES / "fig_aed_berg.png"
    fig.savefig(sortie, dpi=220, facecolor="white")
    print("Figure ->", sortie)


if __name__ == "__main__":
    main()
