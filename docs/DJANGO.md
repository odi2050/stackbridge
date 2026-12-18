# StackBridge 2 — Exploitation Django

La version 2 remplace le serveur Flask par Django 5.2 LTS (WSGI/Waitress), avec SQLite et WhiteNoise pour les ressources locales.
Les modules `services/` restent réutilisés ; l'ancien app.py et l'ancienne interface sont conservés comme référence et ne sont pas démarrés par Docker.
Aucun React, Redis, Celery, service Node ou CDN n'est nécessaire.
L'interface comporte une navigation commune, des documents persistants, un thème sombre et des outils installables séparément.

## Installation et migration

Voir le [README](../README.md) pour le compose de production (`odi2050/stackbridge:latest`) et le compose de développement.

### Depuis Flask 1.2

1. Arrêter l'ancien conteneur, sauvegarder .env et les répertoires data, logs et certs sur un stockage protégé. Conserver l'image 1.2.0 et le compose précédent pour un retour arrière.
2. Préparer une **copie** de data pour déployer Django. Conserver settings.json, .settings.key ou SETTINGS_ENCRYPTION_KEY identique. Ne jamais régénérer la clé de chiffrement d'une configuration existante. Les comptes Flask, le cache temporaire et les sessions ne sont pas migrés automatiquement.
3. Vérifier SECRET_KEY (32 caractères minimum), DJANGO_ALLOWED_HOSTS (inclure localhost et 127.0.0.1 pour la sonde), et la configuration TLS/proxy. Configurer STACKBRIDGE_DATA_PATH vers la copie des données et STACKBRIDGE_PORT vers le port voulu.
4. Démarrer l'image et créer un premier superutilisateur : `docker compose exec stackbridge python manage.py createsuperuser`. Tester la configuration depuis l'administration et créer les comptes locaux nécessaires au fallback.
5. Contrôler OIDC, l'import BookStack et la configuration IA. En cas de retour arrière, restaurer le compose, l'image 1.2.0 et la sauvegarde correspondante ; ne pas réutiliser une base migrée comme état de l'ancienne application.

### Depuis la branche refactor/django déjà testée

Arrêter le conteneur, sauvegarder tout data-django, logs-django et .env. Conserver les clés ; les migrations Django de version 2 sont additives. Dans le nouveau compose, définir `STACKBRIDGE_DATA_PATH=./data-django`, `STACKBRIDGE_LOG_PATH=./logs-django`, `STACKBRIDGE_PORT=5051` et `STACKBRIDGE_CONTAINER_NAME=stackbridge-django` pour retrouver exactement l'instance de test. Retirer les autorisations HTTP de test pour tout déploiement de production et configurer Keycloak en HTTPS.

L'entrypoint applique les migrations et collectstatic ; ne pas lancer plusieurs conteneurs sur la même base SQLite. Les comptes staff accèdent aux paramètres techniques ; les autres comptes ne peuvent ni les lire ni les modifier.

## Fonctions

- Accueil import immédiat, fichiers, dossiers Chromium compatibles webkitdirectory, ZIP, glisser-déposer, DOCX/PDF/Markdown/HTML/TXT/images PNG/JPEG/WebP.
- OCR/PDF et conversion HTML ; versions originale et IA ; révision à partir de commentaires ; téléchargement HTML et publication de la version choisie.
- Mes documents : reprise après reconnexion ou redémarrage, recherche, téléchargement, suppression.
- Historique : auteur (compte Django), livre, identifiant de page, version, statut. Les réussites avant une erreur ne sont pas annulées : vérifier BookStack avant une nouvelle tentative.
- Paramètres BookStack et IA, clés API personnelles uniquement en mémoire des requêtes, journaux de diagnostic et comptes Django.
- OIDC (Keycloak) : configurer issuer, client, secret et URI de retour affichée. Les identités sont séparées par issuer et sub. Les comptes SSO peuvent recevoir les droits complets via un rôle OIDC explicitement configuré ou une permission locale.
- Fallback local : compte Django réel obligatoire, utilisateur ordinaire autorisé seulement si le fallback est configuré et après un échec OIDC récent ; les comptes staff locaux peuvent accéder à l'administration de secours.
- Indicateurs de configuration (pas de sondes réseau réalisées en continu). TLS/PKI : conserver la vérification TLS activée et monter les CA internes dans certs.
- Les documents HTML sont assainis par liste d'autorisation ; les images externes sont écartées, les images incorporées sont conservées.

## Reverse proxy et air-gap

Pour un proxy de confiance, activer TRUST_PROXY_HEADERS, SESSION_COOKIE_SECURE en HTTPS, renseigner DJANGO_ALLOWED_HOSTS et DJANGO_CSRF_TRUSTED_ORIGINS (ex. https://stackbridge.example).
Pour un sous-chemin définir STACKBRIDGE_URL_PREFIX=/import-document et faire retirer ce préfixe par le proxy avant transmission. Le proxy doit fixer les en-têtes Host/Proto et rejeter les valeurs fournies par les clients. Tester le callback OIDC avec l'URL externe exacte.
Empaqueter l'image Docker dans un environnement connecté puis exporter `docker save odi2050/stackbridge:latest -o stackbridge-django.tar` et charger par `docker load -i stackbridge-django.tar`.
Les scripts, styles et polices système sont locaux ; aucun CDN. Les API BookStack, IA et OIDC doivent rester joignables dans le réseau interne.

## Conservation des données

Dans **Paramètres > Apparence et conservation**, choisissez si les documents convertis restent dans **Mes documents**. La version d’origine convertie, la version IA et les demandes de révision font partie du document conservé dans SQLite. Le fichier source sert à la conversion et est supprimé après traitement.

- Conservation active · le nombre de jours est calculé depuis la conversion. La valeur 0 garde les archives sans échéance.
- Conservation désactivée · les nouveaux documents ne sont visibles que pendant la session d’import. Un brouillon est supprimé après publication réussie, déconnexion ou au plus tard après 24 heures. Les archives antérieures restent masquées tant que la conservation est désactivée.
- Le serveur Docker lance le nettoyage au démarrage, puis toutes les minutes. Hors de ce conteneur, exécutez périodiquement `python manage.py maintain_documents`.
- Les événements d’import restent disponibles et les pages BookStack ne sont jamais supprimées par ce nettoyage. Les sauvegardes et historiques précédents suivent leur propre cycle d’effacement.

Simulation de purge :
```bash
docker compose exec stackbridge python manage.py purge_documents --days 90
docker compose exec stackbridge python manage.py purge_documents --days 90 --execute
```

## Validation et limites

```bash
DJANGO_DEBUG=true python manage.py check
DJANGO_DEBUG=true python manage.py makemigrations --check --dry-run
DJANGO_DEBUG=true python manage.py test workspace
```

L'OCR et les appels IA restent synchrones côté serveur (pas de file de tâches distribuée) : tester les gros documents et les usages simultanés avant mise en production. Configurer les délais du reverse proxy ; SQLite convient au premier déploiement, évaluer PostgreSQL si la charge l'exige.
Le jeton personnel fait appliquer les droits BookStack de son propriétaire et attribue les créations à son compte.
Le contrôle automatisé n'est pas une qualification complète sur une infrastructure ; tester une vraie instance BookStack, le fournisseur IA, Keycloak, l'import de dossier, les certificats et le reverse proxy. L'interface utilise des templates Django et du JavaScript existant ; HTMX n'est pas ajouté faute de bénéfice immédiat sur ce parcours.
