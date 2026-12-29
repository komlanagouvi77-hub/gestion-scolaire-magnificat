@echo off
title SERVEUR MAGNIFICAT - SECOURS SOUTENANCE ESGIS
color 0A
echo ======================================================================
echo    SERVEUR LOCAL DE SECOURS - COMPLEXE SCOLAIRE MAGNIFICAT
echo ======================================================================
echo.
echo [1/4] Positionnement dans le dossier du projet...
cd /d "%~dp0"

REM Demonstration LOCALE uniquement : paiements simules et donnees fictives.
set DJANGO_DEBUG=True
set PAIEMENT_MODE_DEMO=True

echo [2/4] Application des migrations et initialisation de demonstration...
venv\Scripts\python.exe gestion_scolaire\manage.py migrate --noinput
venv\Scripts\python.exe gestion_scolaire\manage.py initialiser_systeme --avec-demo

echo [3/4] Ouverture automatique du navigateur sur http://127.0.0.1:8000/app/ ...
start "" "http://127.0.0.1:8000/app/"

echo [4/4] Demarrage du serveur Django...
echo.
echo ======================================================================
echo  LE SERVEUR LOCAL EST EN MARCHE !
echo  - Vous pouvez reduire cette fenetre noire dans la barre des taches.
echo  - NE LA FERMEZ PAS pendant votre soutenance.
echo ======================================================================
echo.
venv\Scripts\python.exe gestion_scolaire\manage.py runserver 0.0.0.0:8000
pause
