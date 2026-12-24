"""
02. Téléchargement des données complémentaires, pour la période des mesures du pont
(février 2014 à août 2018), toutes en UTC :

  1. MET Norway (API Frost), station SN64510 TINGVOLL, valeurs horaires :
     température, humidité, précipitations de l'heure écoulée, vent (vitesse, direction).
  2. MET Norway (API Frost), station SN64330 KRISTIANSUND LUFTHAVN, valeurs horaires :
     pression, vent (vitesse, direction), température.
  3. Kartverket, marégraphe de Kristiansund (KSU) : niveau d'eau observé toutes les 10 min,
     en cm par rapport au niveau moyen de la mer (refcode=msl), en UTC (tzone=0).

Écrit dans donnees/meteo_maree/ :
  - meteo_SN64510_tingvoll.csv
  - meteo_SN64330_kristiansund_lufthavn.csv
  - maree_KSU_kristiansund.csv
  - frost_metadonnees.csv : pour chaque station et variable, la série retenue et les autres
    séries disponibles (capteur, hauteur du capteur, décalage, catégories de performance et
    d'exposition de MET Norway), pour documenter la représentativité des mesures.

Si une station renvoie plusieurs séries pour une même variable (plusieurs capteurs ou
hauteurs), le script garde la plus complète et le signale.

Un fichier déjà présent n'est pas retéléchargé, sauf avec l'option --forcer (toutes les
sources) ou --forcer SN64510 (une seule source). Les coupures réseau sont réessayées 3 fois ;
les mois qui échouent quand même sont listés à la fin et le script se termine en erreur. Dans
ce cas, les données sont écrites dans un fichier « .incomplet.csv », sans écraser le fichier
habituel.

Utilisation (PowerShell, depuis le dossier scripts) :
    $env:FROST_CLIENT_ID = "votre-identifiant-client"
    python 02_telecharger_meteo_maree.py
Identifiant client Frost : variable FROST_CLIENT_ID, sinon saisie masquée. Kartverket : aucune clé.
Durée : quelques minutes (une requête par mois et par source).
"""
import argparse
import getpass
import os
import time
import xml.etree.ElementTree as ET

import pandas as pd
import requests

from commun import METEO_DIR, preparer_dossiers

DEBUT, FIN = pd.Timestamp("2014-02-01"), pd.Timestamp("2018-09-01")
MOIS = list(pd.date_range(DEBUT, FIN, freq="MS"))

STATIONS = {
    "SN64510": ("meteo_SN64510_tingvoll.csv",
                ["air_temperature", "relative_humidity", "sum(precipitation_amount PT1H)",
                 "wind_speed", "wind_from_direction"]),
    "SN64330": ("meteo_SN64330_kristiansund_lufthavn.csv",
                ["surface_air_pressure", "wind_speed", "wind_from_direction", "air_temperature"]),
}
FICHIER_MAREE = "maree_KSU_kristiansund.csv"
FICHIER_META = "frost_metadonnees.csv"


ECHECS = []   # mois non téléchargés, signalés à la fin


def requete(url, **kw):
    """GET avec 3 essais en cas de coupure réseau ou d'erreur passagère du serveur."""
    for essai in range(3):
        try:
            r = requests.get(url, timeout=120, **kw)
            if r.status_code in (429, 500, 502, 503, 504) and essai < 2:
                time.sleep(5 * (essai + 1))
                continue
            return r
        except requests.RequestException as e:
            if essai == 2:
                print("  Erreur réseau :", e)
                return None
            time.sleep(5 * (essai + 1))


def niveau(lv):
    if not isinstance(lv, dict):
        return ""
    return f"{lv.get('levelType', '')} {lv.get('value', '')} {lv.get('unit', '')}".strip()


def frost(client_id, station, elements):
    """Toutes les observations horaires d'une station, en format long, avec leurs métadonnées."""
    lignes = []
    for d0, d1 in zip(MOIS[:-1], MOIS[1:]):
        r = requete("https://frost.met.no/observations/v0.jsonld", auth=(client_id, ""),
                    params={"sources": station, "elements": ",".join(elements),
                            "referencetime": f"{d0:%Y-%m-%d}/{d1:%Y-%m-%d}", "timeresolutions": "PT1H"})
        if r is not None and r.status_code == 404:    # aucune donnée ce mois-là
            continue
        if r is None or r.status_code != 200:
            print("  Erreur Frost", None if r is None else r.status_code, d0.strftime("%Y-%m"),
                  "" if r is None else r.text[:150])
            ECHECS.append(f"Frost {station} {d0:%Y-%m}")
            continue
        for o in r.json().get("data", []):
            for ob in o.get("observations", []):
                lignes.append({"temps": o["referenceTime"], "variable": ob.get("elementId"),
                               "valeur": ob.get("value"), "capteur": o.get("sourceId", station),
                               "niveau": niveau(ob.get("level")), "decalage": ob.get("timeOffset", ""),
                               "performance": ob.get("performanceCategory", ""),
                               "exposition": ob.get("exposureCategory", ""),
                               "code_qualite": ob.get("qualityCode")})
        print(f"  {station} {d0:%Y-%m} : {len(lignes)} valeurs cumulées", end="\r")
    print()
    return pd.DataFrame(lignes)


def choisir_series(long, station):
    """Pour chaque variable, garde la série (capteur, niveau, décalage) la plus complète."""
    cle = ["variable", "capteur", "niveau", "decalage"]
    meta = (long.groupby(cle, dropna=False)
                .agg(n=("valeur", "count"), performance=("performance", lambda s: ",".join(sorted(set(map(str, s))))),
                     exposition=("exposition", lambda s: ",".join(sorted(set(map(str, s))))),
                     debut=("temps", "min"), fin=("temps", "max"))
                .reset_index().sort_values(["variable", "n"], ascending=[True, False]))
    meta["retenue"] = ~meta.duplicated("variable")
    meta.insert(0, "station", station)
    garde = meta[meta["retenue"]][cle]
    choisi = long.merge(garde, on=cle)
    for v, g in meta.groupby("variable"):
        if len(g) > 1:
            print(f"  {station} {v} : {len(g)} séries disponibles, la plus complète est retenue")
    large = choisi.pivot_table(index="temps", columns="variable", values="valeur", aggfunc="first")
    return large, meta


def maree(chemin):
    lignes = []
    for d0, d1 in zip(MOIS[:-1], MOIS[1:]):
        r = requete("https://vannstand.kartverket.no/tideapi.php", params={
            "lat": 63.11392, "lon": 7.73614, "fromtime": f"{d0:%Y-%m-%dT%H:%M}", "totime": f"{d1:%Y-%m-%dT%H:%M}",
            "datatype": "obs", "refcode": "msl", "lang": "en", "interval": 10, "dst": 0, "tzone": 0,
            "tide_request": "locationdata"})
        if r is None or r.status_code != 200:
            print("  Erreur Kartverket", None if r is None else r.status_code, d0.strftime("%Y-%m"))
            ECHECS.append(f"Kartverket KSU {d0:%Y-%m}")
            continue
        for e in ET.fromstring(r.content).iter():
            if "time" in e.attrib and "value" in e.attrib and e.attrib.get("flag", "obs") == "obs":
                lignes.append((e.attrib["time"], float(e.attrib["value"])))
        time.sleep(0.5)  # ne pas surcharger l'API
    df = pd.DataFrame(lignes, columns=["temps", "niveau_eau_cm"]).drop_duplicates("temps")
    if any(e.startswith("Kartverket") for e in ECHECS):
        chemin = chemin.with_name(chemin.name.replace(".csv", ".incomplet.csv"))
        print(f"  Mois manquants : données écrites dans {chemin.name}, le fichier habituel n'est pas modifié")
    df.to_csv(chemin, index=False, lineterminator="\n")
    attendu = int((FIN - DEBUT).total_seconds() // 600)
    print(f"KSU -> {chemin.name} : {len(df)} valeurs, {len(df) / attendu * 100:.2f} % de la période")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--forcer", nargs="*", metavar="SOURCE",
                   help="retélécharger même si le fichier existe : toutes les sources, ou seulement "
                        "celles indiquées (SN64510, SN64330, KSU)")
    args = p.parse_args()
    preparer_dossiers()
    connues = set(STATIONS) | {"KSU"}
    forcer = connues if args.forcer == [] else {x.upper() for x in (args.forcer or [])}
    if forcer - connues:
        raise SystemExit(f"Source inconnue : {', '.join(sorted(forcer - connues))}. "
                         f"Sources possibles : {', '.join(sorted(connues))}.")

    a_faire = {s: v for s, v in STATIONS.items() if s in forcer or not (METEO_DIR / v[0]).exists()}
    if a_faire:
        client_id = os.environ.get("FROST_CLIENT_ID") or getpass.getpass("Identifiant client Frost : ").strip()
        metas = []
        fmeta = METEO_DIR / FICHIER_META
        ancien = pd.read_csv(fmeta) if fmeta.exists() else None
        if ancien is not None:
            metas.append(ancien[~ancien["station"].isin(a_faire)])
        for station, (nom, elements) in a_faire.items():
            print(f"\nMET Norway {station} ...")
            n_echecs = len(ECHECS)
            long = frost(client_id, station, elements)
            if long.empty:
                print(f"  {station} : aucune donnée")
                ECHECS.append(f"Frost {station} : aucune donnée sur toute la période")
                if ancien is not None:      # garder les anciennes métadonnées de la station
                    metas.append(ancien[ancien["station"] == station])
                continue
            large, meta = choisir_series(long, station)
            if len(ECHECS) > n_echecs:      # mois manquants : ne pas écraser un fichier complet
                nom = nom.replace(".csv", ".incomplet.csv")
                print(f"  Mois manquants : données écrites dans {nom}, le fichier habituel n'est pas modifié")
            large.to_csv(METEO_DIR / nom, lineterminator="\n")
            if len(ECHECS) == n_echecs:     # métadonnées mises à jour seulement si complet
                metas.append(meta)
            elif ancien is not None:        # sinon, garder les anciennes métadonnées de la station
                metas.append(ancien[ancien["station"] == station])
            attendu = int((FIN - DEBUT).total_seconds() // 3600)
            print(f"  -> {nom}")
            print((large.notna().sum() / attendu * 100).round(2).to_string(), "\n  (% d'heures présentes sur la période)")
        if metas:
            pd.concat(metas).to_csv(fmeta, index=False, lineterminator="\n")
            print(f"\nMétadonnées des séries -> {fmeta.name}")
    else:
        print("Fichiers MET Norway déjà présents (option --forcer SN64510 ou SN64330 pour les retélécharger).")

    fm = METEO_DIR / FICHIER_MAREE
    if "KSU" in forcer or not fm.exists():
        print("\nKartverket KSU ...")
        maree(fm)
    else:
        print("Fichier de marée déjà présent (option --forcer KSU pour le retélécharger).")

    if ECHECS:
        print("\nATTENTION : ces mois n'ont pas été téléchargés ; relancez avec --forcer pour les sources concernées :")
        for e in ECHECS:
            print("  -", e)
        raise SystemExit(1)
    print("\nTéléchargement complet, sans mois manquant.")


if __name__ == "__main__":
    main()
