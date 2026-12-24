"""
Relance toute la chaîne d'analyse, dans l'ordre : 01, 03, 04, 05, 06.
Le script 02 (téléchargement MET Norway et Kartverket) est à lancer à part, une seule fois,
car il demande l'identifiant client Frost et un accès à Internet.

Utilisation :
    python executer_tout.py --h5 "chemin/vers/data_2Hz.h5"
"""
import subprocess
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
args_h5 = sys.argv[1:]          # transmis tels quels au script 01 (par exemple --h5 CHEMIN)

etapes = [["01_extraire_bergsoysund.py", *args_h5], ["03_joindre.py"], ["04_statistiques.py"],
          ["05_figures.py"], ["06_maquette.py"]]
for etape in etapes:
    print(f"\n=== {etape[0]} ===", flush=True)
    r = subprocess.run([sys.executable, str(ICI / etape[0]), *etape[1:]], cwd=ICI)
    if r.returncode != 0:
        sys.exit(f"Échec de {etape[0]} (code {r.returncode}) : chaîne arrêtée.")
print("\nChaîne terminée. Résultats dans le dossier sorties/.")
