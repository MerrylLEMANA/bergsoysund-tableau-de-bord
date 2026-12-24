"""
Chemins et constantes communs aux scripts du projet Bergsøysund (SDS3786).

Tous les chemins sont relatifs au dossier « Projet » : les scripts fonctionnent
de la même façon sous Windows et sous Linux, quel que soit le dossier courant.
"""
import os
from pathlib import Path

import pandas as pd

PROJET = Path(__file__).resolve().parent.parent
DONNEES = PROJET / "donnees"
SORTIES = Path(os.environ.get("BERGSOYSUND_SORTIES") or PROJET / "sorties")   # modifiable pour les tests
FIGURES = SORTIES / "figures"
CACHE = SORTIES / "cache_extraction"

# Fichier brut NTNU (Zenodo 8051201). Emplacement par défaut, modifiable avec
# l'option --h5 ou la variable d'environnement BERGSOYSUND_H5.
H5_DEFAUT = DONNEES / "data_2Hz.h5"
MD5_ZENODO = "1c845723df748a519171364dff08b199"

# Données météo (MET Norway, Frost) et marée (Kartverket) produites par le script 02.
METEO_DIR = DONNEES / "meteo_maree"

# Tables produites par la chaîne
TABLE_ENREG = SORTIES / "bergsoysund_enregistrements.csv"
TABLE_QUALITE = SORTIES / "bergsoysund_qualite.csv.gz"
TABLE_JOINTE = SORTIES / "bergsoysund_jointe.csv"
RESULTATS = SORTIES / "resultats.json"

G = 9.80665  # accélération de la pesanteur (m/s²) : les accélérations du fichier sont en g

ACCELEROMETRES = [f"{i}{c}" for i in range(1, 8) for c in "NS"]   # 1N, 1S, ..., 7S
AXES = ["x", "y", "z"]          # x le long du pont, y transversal (horizontal), z vertical
ANEMOMETRES = ["A0", "A1", "A2", "A3", "A4", "A5"]
ANEMOMETRES_PONT = ["A1", "A2", "A3", "A4", "A5"]   # A0 : capteur provisoire sous le tablier
RADARS = ["W1", "W2", "W3", "W4", "W5", "W6"]
RADARS_B = ["W1b", "W2b", "W3b", "W4b", "W5b", "W6b"]

# Configurations du système de mesure (article NTNU, table 3). Bornes en UTC, début inclus.
# C'est une période, pas la liste des capteurs présents : voir les colonnes nb_* des tables.
CONFIGURATIONS = [
    ("Preliminary", None, "2014-12-07"),
    ("Basic", "2014-12-07", "2015-03-25"),
    ("Main", "2015-03-25", "2017-05-31"),
    ("Alternative", "2017-05-31", None),
]

# Choix d'analyse par défaut (modifiables)
DUREE_MIN_MIN = 25          # durée minimale d'un enregistrement retenu, en minutes
VIBRATION = "acc_4S_y_std"  # variable « vibration » par défaut : capteur 4S, axe y (transversal)
STATION_VENT = "SN64330"    # station dont on prend le vent : Kristiansund lufthavn


def chemin_h5(argument=None):
    """Chemin du fichier HDF5 : option --h5, sinon BERGSOYSUND_H5, sinon emplacement par défaut."""
    p = argument or os.environ.get("BERGSOYSUND_H5") or H5_DEFAUT
    p = Path(p)
    if not p.exists():
        raise SystemExit(f"Fichier HDF5 introuvable : {p}\n"
                         "Indiquez son emplacement avec --h5 ou la variable BERGSOYSUND_H5.")
    return p


def configuration(t):
    """Nom de la configuration de capteurs active à l'instant t (Timestamp UTC)."""
    for nom, a, b in CONFIGURATIONS:
        if (a is None or t >= pd.Timestamp(a, tz="UTC")) and (b is None or t < pd.Timestamp(b, tz="UTC")):
            return nom
    return None


def preparer_dossiers():
    for d in (SORTIES, FIGURES, CACHE, METEO_DIR):
        d.mkdir(parents=True, exist_ok=True)


def lire_table(chemin, dates=("debut", "fin", "milieu")):
    """Lit une table produite par la chaîne et convertit les colonnes de dates en UTC."""
    df = pd.read_csv(chemin)
    for c in dates:
        if c in df:
            df[c] = en_utc_ns(pd.to_datetime(df[c], utc=True, format="ISO8601"))
    return df


def en_utc_ns(serie):
    """Dates en UTC à la nanoseconde. pandas 3 peut choisir une autre précision (microseconde)
    selon la source, et merge_asof refuse alors de joindre deux séries de précisions différentes."""
    return serie.astype("datetime64[ns, UTC]")
