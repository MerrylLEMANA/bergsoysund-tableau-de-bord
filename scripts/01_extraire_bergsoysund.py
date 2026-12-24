"""
01. Extraction : une ligne par enregistrement du fichier NTNU data_2Hz.h5 (pont de Bergsøysund).

Ce que le script lit :
  - le groupe .global_stats : moyennes et écarts-types que NTNU a calculés pour chaque
    enregistrement et chaque composante (accélérations, vent, vagues, GNSS) ;
  - les attributs de chaque enregistrement (heure de début en UTC, durée réelle) ;
  - la note de qualité de chaque composante (good, acceptable, poor). NTNU a remplacé les
    séries « poor » par des valeurs manquantes (NaN).

Statistiques manquantes : une statistique manquante dans .global_stats ne veut pas dire
« mauvaise qualité ». Le script la recalcule à partir de la série brute quand la série n'est
pas notée « poor » (détails et liste des motifs dans lire_lot). La table de qualité donne pour
chaque composante présente son motif et, si elle a été recalculée, la part d'échantillons
valides ; un capteur absent n'y figure pas.

Ce que le script écrit (dossier sorties/) :
  - bergsoysund_enregistrements.csv : une ligne par enregistrement ;
  - bergsoysund_qualite.csv.gz : une ligne par enregistrement, capteur et composante présents,
    avec la note de qualité et le motif d'une éventuelle statistique manquante.

Unités : accélérations converties de g en m/s² ; vent en m/s et degrés ; vagues : distance
radar-eau en m (l'attribut du fichier indique « mm », mais les valeurs sont en mètres,
entre 3 et 5 m, comme le précise la table 5 de l'article) ; GNSS en m.

Utilisation :
    python 01_extraire_bergsoysund.py --h5 "chemin/vers/data_2Hz.h5"
Options :
    --limite-secondes N : s'arrêter proprement après N secondes (le travail fait est gardé
                          en cache et le script reprend au même endroit à l'appel suivant)
    --md5               : vérifier aussi l'intégrité du fichier (plusieurs minutes pour 8 Go)
    --sans-cache        : tout relire sans utiliser le cache
Durée : la lecture des attributs prend environ 3 minutes.
"""
import argparse
import hashlib
import sys
import time

import h5py
import numpy as np
import pandas as pd

from commun import (ACCELEROMETRES, ANEMOMETRES, ANEMOMETRES_PONT, AXES, CACHE, G, MD5_ZENODO,
                    RADARS, RADARS_B, TABLE_ENREG, TABLE_QUALITE, VIBRATION, chemin_h5, configuration, en_utc_ns,
                    preparer_dossiers)

TAILLE_LOT = 250
# Part minimale d'échantillons valides pour recalculer une statistique. Les séries recalculées
# ont en pratique moins de 7 % de trous ; au-delà de 10 %, l'écart-type d'une série de 30 min
# repose sur une part trop incomplète de l'enregistrement pour être comparé aux autres.
PART_VALIDE_MIN = 0.9


def stats_globales(f):
    """Table des statistiques calculées par NTNU, une ligne par enregistrement."""
    gs = f[".global_stats"]
    col = {"nom": [n.decode() for n in gs["rec_names"][:]]}
    for s in ACCELEROMETRES:
        for ax in AXES:
            col[f"acc_{s}_{ax}_std"] = gs[f"std/acceleration/{s}/{ax}"][:] * G
    for a in ANEMOMETRES:
        col[f"vent_{a}_U_moy"] = gs[f"mean/wind/{a}/U"][:]
        col[f"vent_{a}_U_std"] = gs[f"std/wind/{a}/U"][:]
        col[f"vent_{a}_dir_moy"] = gs[f"mean/wind/{a}/angle"][:]
        col[f"vent_{a}_w_moy"] = gs[f"mean/wind/{a}/w"][:]
        col[f"vent_{a}_T_moy"] = gs[f"mean/wind/{a}/T"][:]
    for w in RADARS + RADARS_B:
        col[f"vague_{w}_h_moy"] = gs[f"mean/wave/{w}/h"][:]
        col[f"vague_{w}_h_std"] = gs[f"std/wave/{w}/h"][:]
    for ax in AXES:
        col[f"gnss_{ax}_moy"] = gs[f"mean/displacement/GNSS/{ax}"][:]
        col[f"gnss_{ax}_std"] = gs[f"std/displacement/GNSS/{ax}"][:]
    return pd.DataFrame(col)


def texte(v):
    return v.decode() if isinstance(v, bytes) else str(v)


# Correspondance entre une composante du fichier et ses colonnes de statistiques :
# (type, composante) -> liste de (nom de colonne, statistique, facteur)
def colonnes_stats(typ, cap, comp):
    if typ == "acceleration":
        return [(f"acc_{cap}_{comp}_std", "std", G)]
    if typ == "wind":
        nom = {"U": "U", "angle": "dir", "w": "w", "T": "T"}[comp]
        out = [(f"vent_{cap}_{nom}_moy", "mean", 1.0)]
        if comp == "U":
            out.append((f"vent_{cap}_U_std", "std", 1.0))
        return out
    if typ == "wave" and comp == "h":
        return [(f"vague_{cap}_h_moy", "mean", 1.0), (f"vague_{cap}_h_std", "std", 1.0)]
    if typ == "displacement":
        return [(f"gnss_{comp}_moy", "mean", 1.0), (f"gnss_{comp}_std", "std", 1.0)]
    return []


def angle_moyen(angle_deg):
    """Direction moyenne vectorielle non pondérée (degrés, 0 à 360), la convention qui reproduit
    le mieux les angles publiés par NTNU (écart médian d'environ 0,1° sur 77 cas contrôlés). Une
    moyenne arithmétique serait fausse : 350° et 10° donneraient 180° au lieu de 0°.
    Renvoie NaN si aucun angle n'est valide ou si la résultante est nulle."""
    r = np.deg2rad(np.asarray(angle_deg, dtype=float))
    r = r[np.isfinite(r)]
    if r.size == 0:
        return np.nan
    s, c = np.sum(np.sin(r)), np.sum(np.cos(r))
    if np.hypot(s, c) < 1e-9 * r.size:
        return np.nan
    v = float(np.rad2deg(np.arctan2(s, c))) % 360.0
    return 0.0 if v >= 360.0 else v     # -1e-15 % 360 donne 360,0


def lire_lot(f, noms, stats):
    """Attributs d'un lot d'enregistrements : début, durée, capteurs présents, notes de qualité.

    Quand une statistique de .global_stats manque alors que la série n'est pas notée poor, elle
    est recalculée ici à partir de la série brute, en ignorant les échantillons manquants (même
    convention que NTNU : écart-type avec ddof = 1 ; direction du vent en moyenne vectorielle
    non pondérée), si au moins PART_VALIDE_MIN des échantillons sont valides.
    Deux causes connues :
      - quelques échantillons manquants dans la série : NTNU calcule alors ses statistiques sans
        ignorer les trous, et un seul trou suffit à les annuler ;
      - le GNSS : NTNU ne publie presque aucune statistique alors que les séries sont complètes,
        pour une raison inconnue. La cote moyenne recalculée suit la marée (contrôle de cohérence).
    L'anémomètre A0 (provisoire, sous le tablier, jugé peu représentatif par NTNU) n'est jamais
    recalculé : NTNU n'en publie aucune statistique et il est exclu de l'analyse.

    Motifs enregistrés pour chaque composante présente :
      ok              statistique publiée par NTNU
      recalcule       statistique recalculée à partir de la série brute
      poor            série notée poor par NTNU : valeur manquante
      trop_de_trous   moins de PART_VALIDE_MIN d'échantillons valides : valeur manquante
      serie_vide      aucun échantillon valide : valeur manquante
      A0_non_recalcule
      sans_statistique  composante sans statistique dans .global_stats (par exemple wave/mh)
    """
    enr, qual, recalc = [], [], []
    for nm in noms:
        r = f[nm]
        ligne = stats.loc[nm]
        capteurs = []
        for typ, g in r.items():
            for cap, sg in g.items():
                capteurs.append(cap)
                for comp, ds in sg.items():
                    q = texte(ds.attrs.get("data_quality", ""))
                    cols = [c for c in colonnes_stats(typ, cap, comp) if c[0] in ligne.index]
                    part_valide = np.nan
                    if not cols:
                        motif = "sans_statistique"
                    elif not any(np.isnan(ligne[c[0]]) for c in cols):
                        motif = "ok"
                    elif q.lower().startswith("poor"):
                        motif = "poor"
                    elif cap == "A0":
                        motif = "A0_non_recalcule"
                    else:
                        x = ds[:].astype(float)
                        part_valide = float(np.isfinite(x).mean()) if x.size else 0.0
                        if part_valide >= PART_VALIDE_MIN:
                            for col, stat, fac in cols:
                                if comp == "angle":
                                    v = angle_moyen(x)
                                else:
                                    v = np.nanmean(x) if stat == "mean" else np.nanstd(x, ddof=1)
                                recalc.append((nm, col, v * fac))
                            motif = "recalcule"
                        else:
                            motif = "trop_de_trous" if part_valide > 0 else "serie_vide"
                    qual.append((nm, typ, cap, comp, q, motif, part_valide))
        enr.append((nm, texte(r.attrs["starttime"]), float(r.attrs["duration"]), " ".join(sorted(capteurs))))
    return enr, qual, recalc


def md5(chemin):
    h = hashlib.md5()
    with open(chemin, "rb") as fh:
        for bloc in iter(lambda: fh.read(16 * 1024 * 1024), b""):
            h.update(bloc)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--h5", help="chemin du fichier data_2Hz.h5")
    p.add_argument("--limite-secondes", type=float, default=0)
    p.add_argument("--md5", action="store_true")
    p.add_argument("--sans-cache", action="store_true",
                   help="ignorer le cache et relire tous les attributs du fichier (environ 3 min)")
    args = p.parse_args()
    t0 = time.time()
    preparer_dossiers()
    h5 = chemin_h5(args.h5)
    if args.md5:
        m = md5(h5)
        print("MD5 :", m, "(identique à Zenodo)" if m == MD5_ZENODO else "(DIFFÉRENT de Zenodo : fichier corrompu ?)")

    with h5py.File(h5, "r") as f:
        stats = stats_globales(f)
        noms = list(stats["nom"])
        st_idx = stats.set_index("nom")
        # le cache ne sert que pour ce fichier (taille, date de modification) et cette version du script
        signature = f"v5_{h5.stat().st_size}_{int(h5.stat().st_mtime)}_{len(noms)}"
        lots = [noms[i:i + TAILLE_LOT] for i in range(0, len(noms), TAILLE_LOT)]
        enr, qual, recalc = [], [], []
        for i, lot in enumerate(lots):
            fichier = CACHE / f"lot_{signature}_{i:03d}.pkl"
            if fichier.exists() and not args.sans_cache:
                e, q, rc = pd.read_pickle(fichier)
            else:
                if args.limite_secondes and time.time() - t0 > args.limite_secondes:
                    print(f"Arrêt volontaire après {i}/{len(lots)} lots. Relancez le script pour continuer.")
                    sys.exit(2)
                e, q, rc = lire_lot(f, lot, st_idx)
                pd.to_pickle((e, q, rc), fichier)
            enr += e
            qual += q
            recalc += rc

    # statistiques recalculées à partir des séries brutes (voir lire_lot)
    stats = st_idx
    for nm, col, v in recalc:
        stats.at[nm, col] = v
    stats = stats.reset_index()

    att = pd.DataFrame(enr, columns=["nom", "debut", "duree_s", "capteurs"])
    df = att.merge(stats, on="nom", how="left", validate="one_to_one")
    df["debut"] = en_utc_ns(pd.to_datetime(df["debut"], utc=True))   # heure de déclenchement en GMT+0
    df["fin"] = df["debut"] + pd.to_timedelta(df["duree_s"], unit="s")
    df["milieu"] = df["debut"] + pd.to_timedelta(df["duree_s"] / 2, unit="s")
    df["duree_min"] = df["duree_s"] / 60
    df["annee"] = df["debut"].dt.year
    df["trimestre"] = df["debut"].dt.tz_convert(None).dt.to_period("Q").astype(str)
    df["configuration"] = df["debut"].map(configuration)
    caps = df["capteurs"].str.split()
    df["nb_accelerometres"] = caps.map(lambda c: sum(x in ACCELEROMETRES for x in c))
    df["nb_anemometres_pont"] = caps.map(lambda c: sum(x in ANEMOMETRES_PONT for x in c))
    df["A0_present"] = caps.map(lambda c: "A0" in c)
    df["nb_radars"] = caps.map(lambda c: sum(x in RADARS for x in c))
    df["nb_radars_b"] = caps.map(lambda c: sum(x in RADARS_B for x in c))
    df["gnss_present"] = caps.map(lambda c: "GNSS" in c)

    premieres = ["nom", "debut", "fin", "milieu", "duree_s", "duree_min", "annee", "trimestre",
                 "configuration", "nb_accelerometres", "nb_anemometres_pont", "A0_present",
                 "nb_radars", "nb_radars_b", "gnss_present", "capteurs"]
    df = df[premieres + [c for c in df.columns if c not in premieres]]

    q = pd.DataFrame(qual, columns=["nom", "type", "capteur", "composante", "qualite_brute", "motif_stat", "part_valide"])
    q["qualite"] = q["qualite_brute"].str.split().str[0].str.lower()
    # statut de la vibration (capteur et axe choisis dans commun.py) : present, recalcule, poor ou absent
    cap_v, ax_v = VIBRATION.split("_")[1:3]
    mv = q[(q["capteur"] == cap_v) & (q["composante"] == ax_v)].set_index("nom")["motif_stat"]
    df["statut_vibration"] = df["nom"].map(mv).map({"ok": "present", "recalcule": "recalcule",
                                                    "poor": "poor", "serie_vide": "absent", "trop_de_trous": "trop_de_trous"}).fillna("absent")
    df.to_csv(TABLE_ENREG, index=False, float_format="%.7g", lineterminator="\n")
    q.to_csv(TABLE_QUALITE, index=False, compression="gzip", lineterminator="\n")

    print(f"{len(df)} enregistrements -> {TABLE_ENREG.name}")
    print(f"{len(q)} notes de qualité -> {TABLE_QUALITE.name}")
    print(f"{len(recalc)} statistiques recalculées à partir des séries brutes ;",
          "motifs :", q["motif_stat"].value_counts().to_dict())
    print("Statut de la vibration :", df["statut_vibration"].value_counts().to_dict())
    print("\nPar configuration :")
    print(df.groupby("configuration", sort=False).agg(
        n=("nom", "size"), debut=("debut", "min"), fin=("debut", "max"),
        duree_mediane_min=("duree_min", "median"), heures=("duree_s", lambda s: round(s.sum() / 3600))).to_string())
    print("\nNotes de qualité :", q["qualite"].value_counts().to_dict())
    print(f"\nTerminé en {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
