# Gestion Scolaire - Complexe Scolaire Magnificat

Systeme d'information de gestion scolaire.

## Installation

1. Creer un environnement virtuel :
   python -m venv venv
   source venv/bin/activate      (Linux/Mac)
   venv\Scripts\activate         (Windows)

2. Installer les dependances :
   pip install -r requirements.txt

3. Copier .env.example vers .env et renseigner les valeurs (notamment la base PostgreSQL).
   Si aucune variable DB_NAME n'est definie, le projet bascule automatiquement sur SQLite (developpement uniquement, avec DJANGO_DEBUG=True)
   (pratique pour demarrer sans installer PostgreSQL tout de suite).

4. Creer la base PostgreSQL (si utilisee) :
   createdb gestion_scolaire_magnificat

5. Appliquer les migrations :
   python manage.py migrate

6. Creer un superutilisateur :
   python manage.py createsuperuser

7. Lancer le serveur :
   python manage.py runserver

## Configuration de production

- Ne deployez jamais le fichier `.env` local. Configurez les variables dans le gestionnaire de secrets de l'hebergeur.
- Definissez `DJANGO_DEBUG=False`, une `DJANGO_SECRET_KEY` aleatoire d'au moins 50 caracteres, et les vrais parametres PostgreSQL (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`). La cle par defaut et les cles courtes sont refusees au demarrage en production.
- Utilisez HTTPS en production. Avec `DJANGO_DEBUG=False`, HTTPS, HSTS et les cookies securises sont actives par defaut ; `DJANGO_SECURE_SSL_REDIRECT=False` ne doit etre defini que si le proxy d'entree force deja HTTPS.
- Apres configuration, verifier le deploiement avec `python manage.py check --deploy`, puis creer le premier administrateur avec `python manage.py createsuperuser`.

- Le deploiement (`initialiser_systeme`) ne cree plus de donnees fictives. Definissez `ADMIN_PASSWORD` pour le compte `admin` ; si celui-ci utilise encore l'ancien mot de passe public, le deploiement s'arrete tant que la variable manque.
- Demonstration en ligne : `DEMO_DATA=True`, `DEMO_PASSWORD=...` et `PAIEMENT_MODE_DEMO=True`. Ne les activez jamais sur la base reelle de l'ecole.
- Un paiement Mobile Money n'est enregistre que si PayGate ou FedaPay le confirme au serveur.

## Exploitation pour l'ecole

- **Base de donnees** : une base gratuite Render expire apres 30 jours. Pour un usage reel, prenez une base payante ou un hebergeur sans expiration. Sans base joignable, le deploiement s'arrete.
- **Fichiers** (photos, logo, cachet, signatures, PDF) : enregistres dans la base (`config/stockage.py`), jamais sur le disque de l'hebergeur. Hors logo, ils ne s'ouvrent qu'avec un lien signe valable 12 heures.
- **Sauvegarde** : bouton dans Parametres, ou `python manage.py sauvegarder dossier`.
- **Restauration** : `python manage.py restaurer fichier.json.gz --confirmer`. Elle REMPLACE toutes les donnees. Depuis un poste local, definissez `DATABASE_URL` avec l'adresse externe de la base.
- **E-mails** : l'offre gratuite de Render bloque l'envoi SMTP. Definissez `BREVO_API_KEY` ou passez a une offre payante.
- **Documents a remettre** : dossier `livraison/`.

## Structure des apps

- comptes        : Utilisateur (base), Administrateur, Enseignant, Parent
- scolarite       : Classe, Matiere, Eleve, Note, Bulletin, Absence
- paiements       : Paiement des frais de scolarite
- communication   : Annonces
