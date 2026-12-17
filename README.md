# StackBridge 2.1 — Plateforme documentaire auto-hébergée

StackBridge est une suite modulaire open source basée sur Django 5.2 LTS. Elle fonctionne en Docker, avec SQLite, sans CDN ni service frontend externe. Le module historique importe des documents vers BookStack ; quatre outils complémentaires partagent les mêmes comptes, paramètres et documents.

| Outil | Fonctionnalités |
|---|---|
| StackBridge | Import DOCX/Word, PDF, Markdown, HTML, TXT, images, dossiers et ZIP ; OCR, prévisualisation, versions originale/IA, révisions et publication BookStack. |
| StackFlow | Éditeur visuel avec blocs, connexions, conditions, branches, actions IA et journal d’exécution. |
| StackAI | Résumés, mots-clés et RAG multi-documents avec citations ; recherche lexicale ou sémantique, historique privé. |
| StackCollab | Partage nominatif, commentaires, coédition de brouillons avec synchronisation, historique et conflits. |
| StackLearn | Création de formations et de QCM, catalogue publié, scores par apprenant. |

Les modules sont inclus dans la même image, activables individuellement avec `STACKBRIDGE_MODULES`. Les documents et les résultats persistent en base. La suite prend en charge les comptes Django, OIDC/Keycloak (Authorization Code + PKCE), le fallback local, les certificats internes et les reverse proxies.

**Migration majeure :** les comptes Flask ne sont pas migrés automatiquement. Si vous avez déjà déployé StackBridge, consultez [la procédure Django et migration](docs/DJANGO.md) avant de remplacer l'image. Le cache Flask n'est pas récupérable comme base de documents. Ne supprimez pas les volumes ni les clés existants.

## Installation Docker

Prérequis : Docker Compose v2, port 5050 libre, accès à BookStack et aux services OIDC/IA si utilisés.

```bash
git clone https://github.com/odi2050/stackbridge.git
cd stackbridge
docker pull odi2050/stackbridge:latest
# Installation neuve uniquement : génère .env sans lancer le serveur ni remplacer un fichier existant.
docker run --rm --entrypoint python -v "$PWD:/config" odi2050/stackbridge:latest /app/scripts/setup_env.py --output /config/.env
```

Modifiez `.env` :
```dotenv
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.100
STACKBRIDGE_MODULES=flow,ai,collab,learn
```

Adaptez l'adresse réseau (sans schéma ni port). Pour HTTPS et un reverse proxy, voir [le guide de configuration](docs/CONFIGURATION.md).

```bash
docker compose up -d
docker compose exec stackbridge python manage.py createsuperuser
docker compose ps
```

Ouvrez `http://ADRESSE_DU_SERVEUR:5050`. L'administration technique se trouve sur `/admin`, et la gestion des comptes sur `/gestion/`. Configurez BookStack, OIDC et le fournisseur IA dans l'administration.

### Mise à jour d'une installation Django existante

Sauvegardez le répertoire de données complet (base SQLite, settings.json, .settings.key), les logs si utiles et `.env` ; arrêtez le conteneur pendant la copie de la base. Pour reprendre l'instance Django de test sur le port 5051, configurez :

```dotenv
STACKBRIDGE_PORT=5051
STACKBRIDGE_CONTAINER_NAME=stackbridge-django
STACKBRIDGE_DATA_PATH=./data-django
STACKBRIDGE_LOG_PATH=./logs-django
```

Conservez SECRET_KEY et SETTINGS_ENCRYPTION_KEY existants. Ne réexécutez pas le générateur. Après récupération de la nouvelle version du compose :

```bash
docker compose pull
docker compose up -d
docker compose logs -f stackbridge
```

Les migrations s'appliquent automatiquement au démarrage. Pour figer une version, définir `APP_VERSION=2.1.0` dans .env ; par défaut le tag reste `latest`.

### Installation sans Internet

Sur une machine connectée :
```bash
docker pull odi2050/stackbridge:latest
docker save -o stackbridge-latest.tar odi2050/stackbridge:latest
```
Transférez le TAR, le compose et les certificats CA publics éventuels. Sur le serveur isolé :
```bash
docker load -i stackbridge-latest.tar
docker compose up -d --pull never
```
Créez la configuration et le superutilisateur comme ci-dessus s'il s'agit d'une installation neuve. Aucun CDN ni service externe n'est nécessaire ; les appels API ciblent vos services configurés.

## Activer la recherche sémantique StackAI

Le RAG multi-documents fonctionne immédiatement en mode lexical BM25. Pour ajouter les embeddings, déclarez un modèle compatible OpenAI dans `.env` :

```dotenv
RAG_EMBEDDING_URL=http://serveur-embeddings:11434/v1
RAG_EMBEDDING_MODEL=nomic-embed-text
RAG_EMBEDDING_API_KEY=
```

L'adresse est un exemple : le fournisseur/model doit être déployé et accessible depuis Docker. En production, utiliser HTTPS et les certificats adaptés. Réindexez vos documents après modification du modèle d'embeddings. Le LLM de génération reste celui configuré dans Administration. La clé du modèle de chat n'est pas transmise à un autre fournisseur.

## Activer ou désactiver les outils

Dans .env, la liste `STACKBRIDGE_MODULES=flow,ai,collab,learn` contrôle les quatre outils. Par exemple `STACKBRIDGE_MODULES=flow,collab` masque et bloque les deux autres outils côté serveur. Une valeur vide désactive les quatre. Les données existantes sont conservées. Recréez le conteneur avec `docker compose up -d --force-recreate`.

- [Guide des modules](docs/MODULES.md)
- [Configuration BookStack, OIDC, IA et PKI](docs/CONFIGURATION.md)
- [Migration et exploitation Django](docs/DJANGO.md)
- [Changelog](CHANGELOG.md)

## Développement

```bash
cp .env.example .env
# Remplacer SECRET_KEY et ajouter l'adresse hôte dans DJANGO_ALLOWED_HOSTS.
docker compose -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.dev.yml exec stackbridge python manage.py createsuperuser
```

Le compose de développement utilise 5051 et des volumes dédiés. Pour exécuter sans Docker, installer les dépendances Python et système (Tesseract, Pandoc, LibreOffice), puis `python manage.py migrate` et `python manage.py runserver` dans un environnement de développement configuré.

Tests : `DJANGO_DEBUG=true python manage.py test workspace` et `python -m pytest -q` (tests historiques des services/Flask). CI : contrôles de migrations, tests Django, scénarios navigateur Playwright, build et publication Docker multiarchitecture.

## Sécurité

En production, conserver OIDC/IA/BookStack sous HTTPS, la vérification TLS activée et les paramètres de proxy réservés au proxy de confiance. Restreindre l'accès au port backend, aux données et aux sauvegardes. Le stockage des contenus est en clair dans SQLite ; les secrets de configuration sont chiffrés par Fernet. Pour les données sensibles, chiffrer le stockage et appliquer une politique de rétention. Seuls les comptes existants explicitement invités accèdent aux discussions privées ; les formations publiées sont visibles de tous les comptes de l'instance.

Licence : MIT.
