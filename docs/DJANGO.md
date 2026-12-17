# StackBridge — branche expérimentale Django

Cette branche remplace le serveur Flask par Django 5.2 LTS (WSGI/Waitress), avec SQLite et WhiteNoise pour les ressources locales.
Les modules `services/` restent réutilisés ; l'ancien app.py et l'ancienne interface sont conservés comme référence et ne sont pas démarrés par Docker.
Aucun React, Redis, Celery, service Node ou CDN n'est nécessaire.
L'interface reprend la page d'accueil Stitch fournie (indigo, zone de dépôt, navigation compacte, documents récents, thème sombre).
Les autres écrans sont des créations adaptées aux services existants : les autres fichiers Stitch n'ont pas été fournis.

## Démarrer à part de la production

```bash
git clone --branch refactor/django https://github.com/odi2050/stackbridge.git stackbridge-django
cd stackbridge-django
cp .env.example .env
# Dans .env, remplacer SECRET_KEY par une clé aléatoire (32 caractères ou plus)
docker compose up -d --build
docker compose exec stackbridge python manage.py createsuperuser
```

Ouvrir http://localhost:5051 (ou ajouter le nom/IP du serveur dans DJANGO_ALLOWED_HOSTS).
Le conteneur utilise le port interne 5050, un port hôte différent, une image locale `stackbridge:django-dev`, et les volumes distincts data-django, logs-django.
Pour tester sur un hôte déjà occupé, adapter le port hôte du compose. Ne pas réutiliser les volumes prod sans sauvegarde et copie.
Lancer les migrations et collectstatic au démarrage (entrypoint).
Créer les comptes et groupes dans /gestion/ avec le superutilisateur Django. Les administrateurs staff accèdent aux paramètres techniques ; les utilisateurs ordinaires ne peuvent ni les lire ni les modifier.
Les anciens hash/mots de passe Flask ne deviennent pas des comptes Django : créer un premier superutilisateur.
La configuration BookStack, OIDC et IA peut être reportée dans l'interface. Pour migrer settings.json déjà chiffré, conserver aussi la clé .settings.key (ou SETTINGS_ENCRYPTION_KEY identique), sur une **copie** de données.

## Fonctions

- Accueil import immédiat, fichiers, dossiers Chromium compatibles webkitdirectory, ZIP, glisser-déposer, DOCX/PDF/Markdown/HTML/TXT/images PNG/JPEG/WebP.
- OCR/PDF et conversion HTML ; versions originale et IA ; révision à partir de commentaires ; téléchargement HTML et publication de la version choisie.
- Mes documents : reprise après reconnexion ou redémarrage, recherche, téléchargement, suppression.
- Historique : auteur (compte Django), livre, identifiant de page, version, statut. Les réussites avant une erreur ne sont pas annulées : vérifier BookStack avant une nouvelle tentative.
- Paramètres BookStack et IA, clés API personnelles uniquement en mémoire des requêtes, journaux de diagnostic et comptes Django.
- OIDC (Keycloak) : configurer issuer, client, secret et URI de retour affichée. Les identités sont séparées par issuer et sub. Les comptes SSO créés ne reçoivent aucun droit d'administration automatiquement.
- Fallback local : compte Django réel obligatoire, utilisateur ordinaire autorisé seulement si le fallback est configuré et après un échec OIDC récent ; les comptes staff locaux peuvent accéder à l'administration de secours.
- Indicateurs de configuration (pas de sondes réseau réalisées en continu). TLS/PKI : conserver la vérification TLS activée et monter les CA internes dans certs.
- Les documents HTML sont assainis par liste d'autorisation ; les images externes sont écartées, les images incorporées sont conservées.

## Reverse proxy et air-gap

Pour un proxy de confiance, activer TRUST_PROXY_HEADERS, SESSION_COOKIE_SECURE en HTTPS, renseigner DJANGO_ALLOWED_HOSTS et DJANGO_CSRF_TRUSTED_ORIGINS (ex. https://stackbridge.example).
Pour un sous-chemin définir STACKBRIDGE_URL_PREFIX=/import-document et faire retirer ce préfixe par le proxy avant transmission. Le proxy doit fixer les en-têtes Host/Proto et rejeter les valeurs fournies par les clients. Tester le callback OIDC avec l'URL externe exacte.
Empaqueter l'image Docker dans un environnement connecté puis exporter `docker save stackbridge:django-dev -o stackbridge-django.tar` et charger par `docker load -i stackbridge-django.tar`.
Les scripts, styles et polices système sont locaux ; aucun CDN. Les API BookStack, IA et OIDC doivent rester joignables dans le réseau interne.

## Conservation des données

Contrairement au cache Flask, les documents convertis, versions IA et commentaires persistent en clair dans SQLite et dans les sauvegardes. Restreindre l'accès au volume, chiffrer le stockage si requis et définir une politique de rétention avant utilisation de documents sensibles.
Supprimer un document ne supprime pas les événements d'import (la page distante BookStack n'est pas supprimée).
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
Les droits Django ne remplacent pas les permissions BookStack : utiliser des tokens personnels quand la traçabilité individuelle est nécessaire.
Cette branche est expérimentale. Le contrôle automatisé n'est pas une qualification en production ; tester une vraie instance BookStack, le fournisseur IA, Keycloak, l'import de dossier, les certificats et le reverse proxy. L'interface utilise des templates Django et du JavaScript existant ; HTMX n'est pas ajouté faute de bénéfice immédiat sur ce parcours.
