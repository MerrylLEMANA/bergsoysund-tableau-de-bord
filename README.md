# Pont flottant de Bergsøysund : tableau de bord de surveillance

Tableau de bord interactif qui montre comment le pont flottant de Bergsøysund (Norvège) réagit aux conditions météorologiques et marines. Il croise trois sources de données ouvertes : les capteurs du pont, la météo et la marée.

Projet réalisé dans le cours SDS 3786 (Laboratoire en science des données) à l'Université d'Ottawa, automne 2026.

*English summary: an interactive Python dashboard (Panel, hvPlot, Bokeh) exploring how the Bergsøysund floating bridge in Norway responds to waves, wind, tide and temperature. It combines the NTNU open monitoring dataset with MET Norway weather and Kartverket tide data.*

![Vue d'ensemble du tableau de bord](images/tableau_de_bord.png)

## Le pont

Le pont de Bergsøysund mesure 931 m et a été ouvert en 1992. Sa partie flottante repose sur 7 pontons en béton, sans ancrage au fond : le pont n'est tenu qu'à ses deux extrémités. La NTNU (Université norvégienne de sciences et de technologie) l'a équipé de capteurs entre 2014 et 2018.

## Les données

| Source | Contenu | Accès |
|---|---|---|
| NTNU, pont de Bergsøysund | accéléromètres sur les 7 pontons, radars de vagues, anémomètres, GNSS ; fichier `data_2Hz.h5` (8,2 Go) | [Zenodo 8051201](https://zenodo.org/records/8051201) |
| MET Norway (API Frost) | météo horaire des stations SN64510 Tingvoll et SN64330 Kristiansund lufthavn | [frost.met.no](https://frost.met.no) (identifiant client gratuit) |
| Kartverket | niveau d'eau du marégraphe de Kristiansund (KSU) | [vannstand.kartverket.no](https://vannstand.kartverket.no) |

Le fichier brut de 8,2 Go n'est pas dans ce dépôt. Les tables déjà jointes, qui suffisent au tableau de bord, sont dans `sorties/`.

L'analyse porte sur la configuration « Main » des capteurs, la seule où le vent du pont, les vagues et le GNSS sont tous mesurés : 2 216 enregistrements d'au moins 25 minutes, de mars 2015 à mai 2017.

## Ce que montrent les données

- **La vibration suit la hauteur des vagues** (corrélation de 0,95). Une fois les vagues connues, le vent mesuré sur le pont n'apporte presque rien de plus : il agit surtout à travers elles.

  ![Vibration selon la hauteur des vagues](images/vibration_et_vagues.png)

- **Le pont monte et descend avec la marée** : la hauteur GNSS suit le niveau d'eau (corrélation de 0,998).
- **La position latérale du pont suit la température** (corrélation de 0,95) : environ 2,6 cm par degré. D'un mois à l'autre, la position moyenne varie sur près de 50 cm. Le lien tient en contrôlant la saison. La dilatation thermique de la structure est une explication plausible, qui reste à démontrer.

  ![Déplacement latéral selon la température](images/deplacement_temperature.png)

- **Aucune dérive de la vibration n'est détectable dans le temps** une fois l'effet de la saison retiré. Une hausse apparente d'environ 7 % par an disparaît quand on tient compte de la saison et du changement du mode d'enregistrement après 2015.

## Le tableau de bord

Huit panneaux, reliés par des filtres globaux (période, régime, direction du vent, vagues, vent, niveau d'eau, pluie) :

1. **État du pont** : vibration de chaque ponton, pontons en alerte et capteurs à vérifier.
2. **Conditions** : vent, vagues, marée et météo dans le temps.
3. **Pontons** : comparaison des pontons entre eux.
4. **Qualité des données** : part des mesures disponibles par période.
5. **Réponse aux conditions** : vibration selon les vagues, le vent ou la météo.
6. **Régimes de conditions** : régimes calme, modéré et fort trouvés par k-means sur les vagues et le vent.
7. **Alertes et dérive** : écart à la vibration attendue, alertes, tendance et prévision.
8. **Déplacement du pont** : position GNSS selon la température ou la marée.

![Panneau « État du pont », filtre « régime calme »](images/etat_du_pont_alertes.png)

*Panneau 1 avec le filtre « Régimes : Calme » : par mer calme, P3 et P5 sont les seuls pontons en alerte (9 et 12 alertes, pour environ 4 attendues par hasard). Une alerte signale un enregistrement à examiner, pas un dommage.*

## Lancer le tableau de bord

Python 3.12 à 3.15 est nécessaire (le lanceur Windows le vérifie). Le projet a été testé avec Python 3.13.

**Sous Windows** : double-cliquer sur `lancer_tableau_de_bord.bat`. Au premier lancement, il crée un environnement `.venv` dans ce dossier et installe les bibliothèques, puis il ouvre le tableau de bord dans le navigateur.

**Sur tout système** :

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate    macOS / Linux : source .venv/bin/activate
pip install -r requirements.txt
cd notebooks
panel serve Tableau_de_bord.ipynb --show
```

## Contenu du dépôt

```
notebooks/
  Tableau_de_bord.ipynb          tableau de bord (Panel)
  Exploration_databridge.ipynb   analyse exploratoire : nettoyage, imputation, k-means, dérive, GNSS
scripts/                         chaîne qui reconstruit la table jointe à partir des données brutes
sorties/
  bergsoysund_jointe.csv.gz      pont + météo + marée joints (6 518 enregistrements), compressé
  bergsoysund_tableau_de_bord.csv  table finale du tableau de bord (configuration Main)
donnees/                         emplacement du fichier data_2Hz.h5 (non publié)
images/                          captures du tableau de bord
```

### Reconstruire les tables (facultatif)

1. Télécharger `data_2Hz.h5` sur Zenodo et le placer dans `donnees/` (c'est l'emplacement par défaut des scripts et du notebook).
2. Demander un identifiant client gratuit à MET Norway : https://frost.met.no/auth/requestCredentials.html
3. Reconstruire la table jointe `sorties/bergsoysund_jointe.csv` (le dépôt en contient une version compressée, `.csv.gz`, que pandas lit directement) :

```bash
cd scripts
pip install -r requirements.txt
# Windows PowerShell : $env:FROST_CLIENT_ID = "votre-identifiant"   macOS / Linux : export FROST_CLIENT_ID="votre-identifiant"
python 02_telecharger_meteo_maree.py
python executer_tout.py
```

4. Exécuter le notebook `notebooks/Exploration_databridge.ipynb` en entier : sa dernière cellule écrit `sorties/bergsoysund_tableau_de_bord.csv`, la table lue par le tableau de bord.

Le notebook d'exploration demande en plus `pip install h5py matplotlib jupyterlab`. Sans le fichier `.h5`, on peut quand même l'exécuter : lancer la première cellule de code (les bibliothèques), puis toutes les cellules à partir de celle qui commence par « # 1. Chemin de la table jointe produite par nos scripts ». Les premières cellules, qui décrivent le fichier brut, échoueront seules.

## Limites

- 85 % des enregistrements datent de 2015, et la plupart sont déclenchés quand un capteur dépasse un seuil : les conclusions sur l'évolution dans le temps restent fragiles.
- Les alertes ne sont pas plus nombreuses que ce que le hasard donnerait sur l'ensemble des données ; une alerte n'est pas un diagnostic de dommage.
- Même avec cinq variables météo, les stations n'expliquent qu'environ la moitié du vent mesuré sur le pont (R² de 0,52 en validation par jour ; 0,26 avec le vent de la station seul) : elles n'ont pas servi à combler les manques.

## Auteurs

- Merryl Emmanuel Lemana Zanga
- Adeline Tepongning

Université d'Ottawa, SDS 3786, sous la direction de la professeure Caroline Barrière.

## Sources et remerciements

Les données du pont sont publiées par le groupe de dynamique des structures de la NTNU sous licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Jeu de données :

> Kvåle, K. A., Fenerci, A., Petersen, Ø. W., Rønnquist, A. et Øiseth, O. (2022). Data set from long-term wave, wind and response monitoring of the Bergsøysund Bridge (version 5) [jeu de données]. Zenodo. https://doi.org/10.5281/zenodo.8051201

Article associé :

> Kvåle, K. A., Fenerci, A., Petersen, Ø. W., Rønnquist, A. et Øiseth, O. (2023). Data Set from Long-Term Wave, Wind, and Response Monitoring of the Bergsøysund Bridge. *Journal of Structural Engineering*, 149(9). https://doi.org/10.1061/JSENDH.STENG-12095

Données météorologiques : MET Norway (Norwegian Meteorological Institute). Données de niveau d'eau : Kartverket (Norwegian Mapping Authority). Les tables de `sorties/` contiennent des valeurs issues de ces trois sources ; leurs conditions d'utilisation respectives s'appliquent.

**Modifications apportées aux données d'origine.** Les tables de `sorties/` ne sont pas les données brutes : nous avons résumé chaque enregistrement du pont (écarts-types, moyennes), converti les accélérations de g en m/s², calculé la hauteur significative des vagues, joint la météo horaire et la marée sur le temps (UTC), imputé 6 vibrations manquantes à partir des capteurs voisins, et ajouté des colonnes calculées (régime, écarts à la vibration et à la position attendues).

## Licence

Le code (notebooks et scripts) est publié sous licence MIT : voir `LICENSE`. Les données restent soumises aux licences de leurs producteurs (voir ci-dessus).
