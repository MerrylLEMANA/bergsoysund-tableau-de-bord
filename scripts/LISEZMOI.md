# Chaîne d'analyse : pont flottant de Bergsøysund (SDS3786)

Ces scripts refont, à partir des fichiers bruts, tous les chiffres et toutes les figures de la
proposition. Aucun chiffre n'est tapé à la main : ils sont tous dans `sorties/resultats.json`.

## Ordre d'exécution

| Script | Rôle | Entrée | Sortie (dossier `sorties/`) |
|---|---|---|---|
| `01_extraire_bergsoysund.py` | une ligne par enregistrement : début, durée réelle, configuration, 14 accéléromètres sur 3 axes, vent A0 à A5, radars W1 à W6 et W1b à W6b, GNSS, notes de qualité | `data_2Hz.h5` (NTNU, Zenodo 8051201) | `bergsoysund_enregistrements.csv`, `bergsoysund_qualite.csv.gz` |
| `02_telecharger_meteo_maree.py` | météo horaire MET Norway (Tingvoll, Kristiansund lufthavn) et niveau d'eau Kartverket (KSU) | Internet, identifiant Frost | `donnees/meteo_maree/*.csv` |
| `03_joindre.py` | jointure en UTC et variables dérivées (vibration, vent du pont, Hs) | sorties de 01 et 02 | `bergsoysund_jointe.csv`, `jointure_info.json` |
| `04_statistiques.py` | disponibilités, descriptions, corrélations (Pearson et Spearman, avec n), régressions | sortie de 03 | `resultats.json` |
| `05_figures.py` | figure d'analyse exploratoire | sorties de 03 et 04 | `figures/fig_aed_berg.png` |
| `06_maquette.py` | maquette du tableau de bord, avec les données réelles filtrées (filtres globaux et locaux dessinés) | `bergsoysund_jointe.csv` | `figures/fig_maquette_berg.png`, `maquette_etat.json` |

## Commandes (PowerShell, depuis ce dossier)

Une seule fois, pour télécharger la météo et la marée :

```
$env:FROST_CLIENT_ID = "votre-identifiant-client"
python 02_telecharger_meteo_maree.py
```

Puis, chaque fois qu'on veut tout recalculer :

```
python executer_tout.py --h5 "C:\chemin\vers\data_2Hz.h5"
```

Sans `--h5`, le fichier est cherché dans `donnees/data_2Hz.h5` (à la racine du dépôt).
`python 01_extraire_bergsoysund.py --h5 ... --md5` vérifie aussi l'intégrité du fichier
(somme MD5 publiée par Zenodo : `1c845723df748a519171364dff08b199`).

Bibliothèques : voir `requirements.txt` (`python -m pip install -r requirements.txt`).
Versions minimales : pandas 2.0, matplotlib 3.6. Chaîne testée sur Linux avec Python 3.10.12,
pandas 2.3.3, numpy 2.2.6, scipy 1.15.3, h5py 3.16.0, matplotlib 3.10.9 (fichier complet), et avec
Python 3.13, pandas 3.0.5, numpy 2.5.3, scipy 1.18.1, matplotlib 3.11.2 (extrait de 83
enregistrements) : sorties identiques octet pour octet. Les fichiers sont toujours écrits avec
des fins de ligne Unix, pour être identiques sous Windows et sous Linux.

## Vérifier une installation

Relancer toute la chaîne sans cache, puis comparer l'empreinte de `sorties/resultats.json` :

```
python executer_tout.py --h5 "C:\chemin\vers\data_2Hz.h5" --sans-cache
Get-FileHash ..\sorties\resultats.json -Algorithm MD5
```

Empreinte attendue (version du 23 octobre 2026) : `d67cc8fda4f2cb4e0195e188c40afc8e`.

Le script 02 réessaie 3 fois en cas de coupure. Les mois qui échouent quand même sont listés
à la fin, et le script se termine en erreur. `--forcer` retélécharge tout ; `--forcer SN64510`
ne retélécharge que Tingvoll (utile pour obtenir les métadonnées de ses capteurs).

## Choix d'analyse (modifiables dans `commun.py`)

- **Enregistrements retenus** : ceux d'au moins 25 min (`DUREE_MIN_MIN`). Les durées vont de
  quelques secondes à 6 h ; près d'un tiers dure 5 min ou moins, surtout en 2014.
- **Vibration** : écart-type de l'accélération transversale (axe y) du capteur 4S, au milieu du
  pont, en m/s² (`VIBRATION`). Le capteur 4S existe dans toutes les configurations.
- **Vent du pont** : moyenne des vitesses moyennes des anémomètres A1 à A5 disponibles. A0
  (provisoire, sous le tablier) est exclu. Direction du pont : moyenne vectorielle des anémomètres, chacun pondéré par sa vitesse.
- **Nombre de capteurs** : Hs et le vent du pont sont des moyennes sur les capteurs disponibles,
  dont le nombre varie (colonnes `nb_radars_valides`, `nb_anemometres_valides`).
- **Hs** : 4 fois la moyenne des écarts-types de la distance radar-eau des radars actifs (W1 à W6,
  ou W1b à W6b à partir du 31 mai 2017). C'est une approximation de la hauteur significative.
- **Vent de station** : Kristiansund lufthavn (`STATION_VENT`), plus exposée que Tingvoll. Tant
  que le script 02 n'a pas téléchargé ce vent, le script 03 prend celui de Tingvoll et le signale.

## Valeurs manquantes : capteur absent, qualité « poor » ou statistique non calculée

Une statistique manquante dans le groupe `.global_stats` de NTNU ne veut pas dire « mauvaise
qualité » : NTNU la calcule sans ignorer les trous, donc quelques échantillons manquants
suffisent à l'annuler. Le script 01 la recalcule à partir de la série brute (même convention :
écart-type avec ddof = 1) quand la série n'est pas notée « poor » et qu'au moins 90 % de ses
échantillons sont valides. La table `bergsoysund_qualite.csv.gz` donne pour chaque composante
présente son motif et la part d'échantillons valides des séries recalculées :

| Motif | Sens | Valeur dans les tables |
|---|---|---|
| `ok` | statistique publiée par NTNU | gardée |
| `recalcule` | statistique recalculée à partir de la série brute | recalculée |
| `poor` | série notée « poor » par NTNU | manquante |
| `trop_de_trous` | moins de 90 % d'échantillons valides | manquante |
| `serie_vide` | aucun échantillon valide | manquante |
| `A0_non_recalcule` | anémomètre A0, jamais publié par NTNU, exclu de l'analyse | manquante |
| `sans_statistique` | composante sans statistique dans le fichier (par exemple `wave/mh`) | sans objet |

Un capteur absent n'y figure pas. La colonne `statut_vibration` résume le motif de la vibration.
Les directions de vent recalculées sont des moyennes vectorielles non pondérées, la convention
qui reproduit le mieux les angles publiés par NTNU.
Pour le GNSS, NTNU ne publie presque aucune statistique alors que les séries sont complètes,
pour une raison inconnue : elles sont presque toutes recalculées. Contrôle de cohérence : la
cote moyenne du GNSS suit le niveau d'eau de KSU, ce qu'on attend d'un pont flottant.

## Configurations du système de mesure (article NTNU, table 3)

| Configuration | Période (UTC) | Capteurs |
|---|---|---|
| Preliminary | jusqu'au 6 décembre 2014 | accéléromètres des pontons 2 à 6 seulement |
| Basic | 7 décembre 2014 au 24 mars 2015 | accéléromètres, A0, radars W1 à W6 |
| Main | 25 mars 2015 au 30 mai 2017 | accéléromètres, A1 à A5, W1 à W6, GNSS |
| Alternative | à partir du 31 mai 2017 | accéléromètres, A1 à A5, W1b à W6b, GNSS |

La configuration est la période de l'article dans laquelle tombe le début de l'enregistrement,
pas la liste des capteurs présents (par exemple, ni vent ni vagues du 8 au 14 décembre 2014).

## Règles de jointure (tout en UTC)

- Valeurs horaires ponctuelles : l'heure la plus proche du milieu réel de l'enregistrement.
- Pluie (cumul de l'heure écoulée, horodaté à la fin de l'heure) : intensité moyenne en mm/h
  sur toutes les heures qui chevauchent l'enregistrement ; manquante si l'une d'elles manque.
- Marée (10 min) : moyenne sur la durée de l'enregistrement, ou valeur la plus proche s'il est
  trop court.

## Bien citer les chiffres

`resultats.json` donne chaque chiffre avec sa population (tous les enregistrements, ceux d'au
moins 25 min, ou une configuration), son nombre n et sa période. Les citer ensemble. Les R²
sont des ajustements sur l'échantillon : le vent et les vagues étant très corrélés, ils ne
séparent pas leurs effets.

## Limites connues

- Le mode de déclenchement précis (capteur, seuil) n'est pas décrit dans le fichier.
- Hs inclut le faible mouvement vertical du pont au droit des radars.
- Les séries notées « poor » sont remplacées par des valeurs manquantes par NTNU.
- La dispersion de la vibration croît avec Hs : un seuil d'alerte en multiples de σ doit en tenir compte.
