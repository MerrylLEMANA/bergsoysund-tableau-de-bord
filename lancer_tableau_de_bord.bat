@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Tableau de bord du pont de Bergsoysund

echo.
echo  Tableau de bord du pont flottant de Bergsøysund (SDS 3786, groupe 12)
echo  ----------------------------------------------------------------------
echo.

rem 1. Trouver une version de Python prise en charge (3.12 à 3.15), de préférence avec le lanceur « py » de python.org
set "PY="
where py >nul 2>nul && (
    for %%V in (3.13 3.14 3.12 3.15) do (
        if not defined PY (
            py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V"
        )
    )
)
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY goto pas_de_python
%PY% -c "import sys; sys.exit(0 if (3, 12) <= sys.version_info[:2] <= (3, 15) else 1)" >nul 2>nul
if errorlevel 1 goto version_non_prise_en_charge

rem 2. Première utilisation : environnement propre au tableau de bord, dans ce dossier (rien n'est modifié ailleurs)
if exist ".venv\installation_terminee.txt" goto lancer
echo  Première utilisation : installation des bibliothèques.
echo  Cela prend quelques minutes et demande une connexion Internet. Ne fermez pas cette fenêtre.
echo.
rem Une installation interrompue ou ratée (sans le fichier témoin) est effacée et refaite proprement
if exist ".venv" rmdir /s /q ".venv"
if not exist ".venv\Scripts\python.exe" (
    %PY% -m venv .venv
    if errorlevel 1 goto erreur_installation
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto erreur_installation
echo installation reussie > ".venv\installation_terminee.txt"
echo.
echo  Installation terminée.
echo.

:lancer
rem 3. Lancer le tableau de bord ; il s'ouvre dans le navigateur (port libre choisi automatiquement)
echo  Le tableau de bord s'ouvre dans votre navigateur dans quelques secondes.
echo  Pour l'arrêter, fermez cette fenêtre.
echo.
cd notebooks
"..\.venv\Scripts\python.exe" -m panel serve Tableau_de_bord.ipynb --show --port 0
echo.
echo  Le tableau de bord s'est arrêté.
pause
exit /b 0

:pas_de_python
echo  Python n'est pas installé sur cet ordinateur.
echo  Installez Python 3.13 depuis https://www.python.org/downloads/windows/ ,
echo  en cochant « Add python.exe to PATH » au début de l'installation,
echo  puis double-cliquez de nouveau sur ce fichier. Voir README.md.
echo.
pause
exit /b 1

:version_non_prise_en_charge
echo  Aucune version de Python prise en charge n'a été trouvée : il faut Python 3.12, 3.13, 3.14 ou 3.15.
echo  (Le raccourci « python » du Microsoft Store ne suffit pas.)
echo  Installez Python 3.13 depuis https://www.python.org/downloads/windows/ ,
echo  en cochant « Add python.exe to PATH », puis double-cliquez de nouveau sur ce fichier. Voir README.md.
echo.
pause
exit /b 1

:erreur_installation
echo.
echo  L'installation n'a pas abouti. Vérifiez la connexion Internet, puis relancez ce fichier.
echo  Si le problème continue, supprimez le dossier caché « .venv » dans ce dossier et relancez.
echo.
pause
exit /b 1
