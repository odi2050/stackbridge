# StackPortal

StackPortal fournit le portail, les comptes, les droits d’accès et le suivi des tâches. Avec un répertoire de modules vide, la navigation affiche uniquement les fonctions du portail.

| Application | Fonctions |
|---|---|
| StackBridge | Import de lots PDF, Word, texte, Markdown, HTML, images ou ZIP. OCR et aperçu, mode images uniquement, réécriture IA, publication et suivi BookStack. |
| StackAI | Résumé, mots-clés, questions sur plusieurs sources et collections RAG privées. Sources acceptées dans ce module : pages BookStack et fichiers texte ou Markdown. |
| StackLearn | Génération de cours et de QCM à partir de pages BookStack ou de fichiers texte et Markdown. Brouillon modifiable, publication, correction et historique des essais. |

La plateforme dispose d’un processus web et d’un processus de fond qui partagent le même volume SQLite. Les modules sont des extensions Django installées localement. Chaque module a son paquet, ses routes et son image de distribution. L’image du portail ne contient aucun des trois paquets. Le processus de fond utilise la même image de portail et le même montage de modules que le processus web.

## Démarrer avec le portail seul

Depuis la racine du dépôt, sur la branche StackPortal, ouvrez le dossier de déploiement.

```bash
cd deploy/stackportal
cp .env.example .env
openssl rand -hex 32
```

Insérez la valeur générée dans `STACKPORTAL_SECRET_KEY`. Pour ouvrir le site depuis un autre poste, ajoutez le nom DNS ou l’adresse du serveur à `STACKPORTAL_ALLOWED_HOSTS`. La configuration de test utilise le port **5052** et un volume `stackportal_portal_data` distinct de StackBridge V2.

```bash
mkdir -p installed-modules certs
docker compose build portal
docker compose up -d
docker compose exec portal python manage_portal.py createsuperuser
```

Ouvrez `http://localhost:5052` ou l’adresse configurée. Dans **Préférences**, un administrateur choisit le démarrage de l’organisation. Le choix individuel prime. Si l’application n’est plus disponible, le système utilise la préférence suivante ou l’accueil. L’accueil reste accessible via le logo. Dans **Administration**, une règle d’accès peut limiter un module à des groupes. Sans règle restrictive, il est accessible aux comptes actifs. Cette installation utilise des comptes locaux propres à ce portail.

## Installer un module

Construisez et installez uniquement les extensions utiles. Exemple pour StackAI, depuis `deploy/stackportal`.

```bash
docker build -f Dockerfile --target ai -t stackportal/ai:dev ../..
./install-module.sh ai
docker compose stop worker
docker compose up -d --force-recreate portal
docker compose up -d --force-recreate worker
```

Pour StackBridge et StackLearn, utilisez respectivement `bridge` et `learn` à la place de `ai`. Le portail détecte le manifeste et applique les migrations à son redémarrage. Pour retirer un module, arrêtez le worker, déplacez son dossier hors de `installed-modules` puis recréez les deux services. Il réapparaît avec ses données locales si vous réinstallez le même module et conservez le volume. Une tâche interrompue en cours de traitement est signalée comme telle dans l’activité.

Pour un serveur isolé, construisez d’abord les images du portail et des modules sur un poste connecté avec la même architecture CPU. Exportez-les avec `docker save`, transférez-les avec le dossier de déploiement et chargez-les avec `docker load`. Installez les modules à partir de ces images locales, puis démarrez avec `docker compose up -d --no-build --pull never`. StackBridge embarque Tesseract et les données OCR en français et anglais dans son paquet.

## Connexions

- **BookStack**. Configurez `STACKPORTAL_BOOKSTACK_URL`. Les utilisateurs peuvent connecter leur jeton personnel dans chaque module. Le jeton est commun à leur session du portail. Pour autoriser un accès partagé, configurez le jeton de lecture pour StackAI et StackLearn ou le jeton d’écriture pour StackBridge. Avec un jeton de lecture partagé, toutes les personnes autorisées à utiliser ces modules peuvent lire les sources accessibles au jeton. L’import en images requiert la création et la modification de pages ainsi que la création d’images de galerie.
- **IA**. Configurez `STACKPORTAL_AI_URL` avec la racine de l’API compatible OpenAI, par exemple `http://serveur-ia:8000/v1`, et renseignez le modèle. Ajoutez la clé si le serveur la demande. Les passages pertinents et les extraits destinés aux cours sont envoyés à ce fournisseur. L’amélioration StackBridge traite le texte. Les images restent dans la version originale.
- **RAG**. Dans StackAI, créez une collection, ajoutez vos sources et lancez leur indexation. Une collection accepte jusqu’à 20 sources. Le portail conserve les passages indexés sur son volume. Les pages BookStack sont relues avec le jeton courant avant interrogation. Une page inaccessible interrompt la tâche. La recherche lexicale fonctionne sans service de vecteurs. `RAG_EMBEDDING_MODEL` et, si nécessaire, `RAG_EMBEDDING_URL` et `RAG_EMBEDDING_API_KEY` activent le reclassement hybride avec un fournisseur compatible OpenAI. Les réponses et leurs citations restent disponibles sept jours dans **Activité**.
- **HTTPS**. Si un proxy termine TLS, activez `STACKPORTAL_TRUST_PROXY` uniquement s’il remplace lui-même l’en-tête `X-Forwarded-Proto`. Renseignez l’origine HTTPS dans `STACKPORTAL_CSRF_TRUSTED_ORIGINS` et activez `STACKPORTAL_SECURE_COOKIES`. Placez les autorités de confiance internes au format CRT dans `certs/` avant de recréer les services. Le reverse proxy doit accepter la taille des fichiers autorisée par le portail.

## Publication en images

Dans StackBridge, ouvrez d’abord l’original après conversion. Une page dont l’OCR échoue conserve son image et affiche un avertissement. L’option **PDF et images en mode images uniquement** permet de contourner complètement l’OCR pour les scans.

La publication crée une page, verse les images dans sa galerie BookStack, puis remplace les images embarquées dans le HTML par les URL de la galerie. En cas de refus HTTP définitif, une seconde tentative sur le même document, la même version et le même livre reprend la publication connue. Si une réponse est perdue ou ambiguë, le portail bloque la répétition de cette opération et indique l’étape à vérifier. Consultez la page éventuellement créée dans BookStack et les journaux du worker. Les pages partielles peuvent être visibles dans le livre de destination pendant le traitement.

```bash
docker compose logs -f worker
```

## Validation en développement

Depuis la racine du dépôt, avec les dépendances de développement installées.

```bash
export STACKPORTAL_DEBUG=true
export STACKPORTAL_MODULE_DIR="$PWD/portal_plugins"
python manage_portal.py check
python manage_portal.py test portal_tests
DJANGO_DEBUG=true python manage.py test workspace
python -m pytest -q
```

## Interface et réglages depuis le portail

Le bouton de thème, dans la barre latérale, mémorise le mode clair ou sombre dans le navigateur. Les réglages complémentaires des formulaires s’ouvrent à la demande.

En tant qu’administrateur, ouvrez **Paramètres**. Les sections disponibles dépendent des modules installés. Les valeurs enregistrées s’appliquent aux processus web et de fond et priment sur les valeurs de `.env`. Les secrets existants ne sont pas renvoyés dans le formulaire. Laissez un secret vide pour le conserver ou utilisez la case dédiée pour l’effacer. Les réglages de déploiement (ports, HTTPS, volumes et clé du portail) restent dans la configuration Docker.

Après une mise à jour de la branche, reconstruisez le portail et les images des modules installés, remplacez les paquets puis recréez les services. Le volume de données existant applique les migrations au démarrage.

## StackBridge dans le portail

L’entrée **StackBridge** ouvre l’espace de travail V2 d’origine à l’adresse `/stackbridge/`. Les écrans, menus et actions V2 sont repris depuis les mêmes templates, fichiers statiques et vues. La préparation, l’amélioration IA et la publication utilisent le worker. Le navigateur suit le résultat dans la page d’import elle-même. La galerie BookStack reçoit les images et les publications réutilisent les étapes déjà confirmées.

Les anciens documents de la version Portal restent accessibles via **Documents de l’atelier Portal**. Le nouveau parcours utilise les tables V2 dans la base du portail. Les fichiers d’une installation V2 autonome utilisant un autre volume ne sont pas importés automatiquement. Gardez cette instance et son volume accessibles si vous avez des documents ou comptes historiques à reprendre. Une mise à jour du déploiement Portal réutilise son propre volume.

Lorsque StackBridge est installé, **Paramètres → BookStack, IA et journaux** ouvre le panneau V2. Il reprend les réglages partagés déjà saisis dans Portal tant que vous n’avez pas enregistré de valeurs dans le panneau V2. Les modules installés gardent leurs propres sections (OCR, RAG, préférences StackLearn). Avec StackBridge installé, les réglages BookStack et IA de V2 alimentent aussi StackAI et StackLearn.

En HTTPS, la PWA de StackBridge utilise la portée `/stackbridge/`. Si vous activez OIDC, utilisez l’URL de retour affichée dans le panneau V2, qui contient le préfixe `/stackbridge/`.

### Relevé de reprise

| Parcours existant | Point d’intégration |
|---|---|
| Dépôt, fichiers, dossiers et ZIP, conversion, chapitres | Interface et validation V2. Le worker appelle la conversion V2. |
| Aperçu, choix des versions, révision IA et export | Parcours et API V2. Le navigateur interroge le résultat des traitements différés. |
| Livres, jeton personnel et publication | Chargement automatique V2 et bouton de rechargement. API V2 et galerie pour les images. |
| Documents, historique et conservation | Écrans, audit et règles de V2. Les documents du premier atelier Portal restent accessibles. |
| BookStack, IA, journaux, personnalisation, OIDC et PWA | Écrans et routes V2, montés sous `/stackbridge/`. |
| StackAI et StackLearn | Paquets Portal indépendants. |

Pour mettre à jour le labo, reconstruisez le portail et les paquets des modules installés. Les paquets précédents doivent être déplacés hors de `installed-modules` avant d’installer les nouveaux. La migration de la base se lance au démarrage du portail.
