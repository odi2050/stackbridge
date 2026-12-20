# StackBridge 2.2

StackBridge importe des documents dans BookStack depuis une interface auto-hébergée. Le socle prend en charge les dossiers, les ZIP, Word, PDF, Markdown, HTML, TXT et les images. Il propose l’OCR, l’aperçu, l’amélioration par IA et la publication de la version sélectionnée. Les fichiers peuvent être conservés pour une reprise ultérieure ou supprimés à la fin de la session d’import.

| Module facultatif | Source et usage |
|---|---|
| StackFlow | Exécute des validations, des conditions et des analyses sur une page BookStack. |
| StackAI | Résume une page ou répond à une question sur plusieurs pages avec les sources. |
| StackCollab | Affiche les discussions de BookStack et publie des commentaires ou réponses avec un jeton personnel. |
| StackLearn | Génère un cours et un QCM depuis une page BookStack. Le créateur peut publier le cours après relecture. |

## Installation Docker

Prérequis · Docker Compose v2, port 5050 disponible et accès à BookStack. Ajoutez un fournisseur OpenAI-compatible si vous souhaitez utiliser l’IA.

```bash
git clone https://github.com/odi2050/stackbridge.git
cd stackbridge
docker pull odi2050/stackbridge:latest
docker run --rm --entrypoint python -v "$PWD:/config" odi2050/stackbridge:latest /app/scripts/setup_env.py --output /config/.env
```

Le générateur refuse de remplacer un fichier `.env` existant. Ajustez `DJANGO_ALLOWED_HOSTS` pour inclure le nom ou l’adresse utilisée par les navigateurs, puis démarrez le socle.

```bash
docker compose up -d
docker compose exec stackbridge python manage.py createsuperuser
```

Ouvrez `http://ADRESSE_DU_SERVEUR:5050`. Configurez la connexion BookStack et, si nécessaire, OIDC et l’IA dans **Paramètres**. Utilisez **Comptes et droits** pour définir les permissions des utilisateurs et des groupes.

## Installer les modules souhaités

Chaque module est publié à part. Installez uniquement ceux que vous utilisez et gardez leur version identique à celle du socle. Exemple avec StackFlow et StackCollab.

```bash
scripts/install-module.sh flow 2.2.0
scripts/install-module.sh collab 2.2.0
```

```dotenv
APP_VERSION=2.2.0
STACKBRIDGE_MODULES=flow,collab
```

```bash
docker compose up -d --force-recreate
```

`STACKBRIDGE_MODULE_PATH` définit le dossier monté en lecture seule dans le conteneur. Si vous personnalisez ce chemin, exportez la même valeur pour le script d’installation et renseignez-la dans `.env`. Une liste `STACKBRIDGE_MODULES` vide désactive les modules. Attribuez ensuite la permission de chaque module aux groupes concernés. Pour interroger BookStack, utilisez un jeton API personnel ou configurez un jeton de lecture partagé distinct du jeton d’import.

## Mettre à jour une instance existante

Arrêtez l’ancien conteneur et sauvegardez le volume de données, les journaux si nécessaires et `.env`. Récupérez le nouveau Compose pour ajouter le montage des modules. Conservez `SECRET_KEY`, la clé des paramètres et le chemin du volume. Pour une installation de test sur 5051, conservez vos valeurs `STACKBRIDGE_PORT`, `STACKBRIDGE_CONTAINER_NAME`, `STACKBRIDGE_DATA_PATH` et `STACKBRIDGE_LOG_PATH`.

```bash
docker compose pull
docker compose up -d
docker compose logs -f stackbridge
```

Les migrations s’appliquent au démarrage. Sur une installation 2.1, installez les modules souhaités et attribuez leurs droits pour faire réapparaître les menus. Les modèles StackFlow existants sont réutilisables sur les pages BookStack. Les autres données des parcours de la 2.1 restent dans la sauvegarde et dans la base selon votre politique de conservation. Pour une migration depuis Flask 1.x, suivez le [guide de migration](docs/DJANGO.md).

## Déployer hors ligne

Sur une machine connectée, téléchargez et exportez le socle et les seuls modules sélectionnés. Choisissez des images qui correspondent à l’architecture du serveur, par exemple `linux/amd64`.

```bash
docker pull --platform linux/amd64 odi2050/stackbridge:2.2.0
docker pull --platform linux/amd64 odi2050/stackbridge:flow-2.2.0
docker save -o stackbridge-2.2.0.tar odi2050/stackbridge:2.2.0 odi2050/stackbridge:flow-2.2.0
```

Transférez le TAR, le compose, le script d’installation et les certificats CA internes éventuels. Sur le serveur isolé, configurez `APP_VERSION=2.2.0` et `STACKBRIDGE_MODULES=flow` dans `.env`, puis exécutez les commandes suivantes.

```bash
docker load -i stackbridge-2.2.0.tar
scripts/install-module.sh flow 2.2.0
docker compose up -d --pull never
```

## Documentation et développement

- [Modules, droits et sources BookStack](docs/MODULES.md)
- [Configuration BookStack, OIDC, IA et PKI](docs/CONFIGURATION.md)
- [Migration et conservation](docs/DJANGO.md)
- [Historique des versions](CHANGELOG.md)

Le compose de développement inclut les modules du dépôt et utilise le port 5051. Pour exécuter StackBridge sans Docker, installez les dépendances Python et Tesseract, appliquez les migrations, puis lancez `python manage.py runserver` dans un environnement de développement. Exécutez `DJANGO_DEBUG=true python manage.py test workspace` et `python -m pytest -q` pour les tests backend.

Licence MIT.

## StackPortal

La branche `feature/stackportal` contient le nouveau portail et ses extensions indépendantes. Suivez le [guide StackPortal](deploy/stackportal/README.md) pour l’installer à côté de StackBridge V2.
