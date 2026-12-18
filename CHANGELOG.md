# Changelog

Toutes les modifications importantes de StackBridge sont documentées ici. Le projet suit [Semantic Versioning](https://semver.org/lang/fr/) et le format [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/).

## [2.2.0] - 2026-12-18

- Import simplifié, livres chargés à l’ouverture, prévisualisation et publication harmonisées, options avancées repliées.
- Nom et logo configurables, conservation personnalisable et purge automatique des documents convertis.
- Permissions sur les modules et le socle, équivalence administrateur OIDC et administrateur local via un rôle explicite.
- StackFlow, StackAI, StackCollab et StackLearn exploitent les pages et les discussions de BookStack.
- Images facultatives par module et socle allégé. Les migrations sont additives. Pour une mise à niveau, utilisez le nouveau Compose et attribuez les droits des modules souhaités.

## [2.1.0] - 2026-12-17

- StackFlow : éditeur visuel de graphes par glisser-déposer avec connexions, branches, conditions, validations humaines, blocs IA, exécutions figées et reprise des erreurs.
- StackAI : bibliothèque RAG multi-documents, index persistants, classement BM25 et embeddings OpenAI-compatibles facultatifs, réponses sourcées et détection des index obsolètes.
- StackCollab : partage lecture/édition, brouillons texte/Markdown à plusieurs utilisateurs, présence, sauvegarde automatique, fusion des modifications disjointes, résolution des conflits et historique de révisions.
- Tests backend et nouveaux scénarios navigateur Playwright. Migrations additives ; conserver les volumes et clés existants.

## [2.0.0] - 2026-12-17

- Migration de l'application vers Django 5.2 LTS : comptes, rôles, stockage persistant, OIDC et fallback local.
- StackFlow : modèles d'étapes, exécutions, progression, journal et action de résumé IA.
- StackAI : résumés, mots-clés et questions sur des extraits de documents, avec historique privé.
- StackCollab : partage nominatif, accès de relecture, commentaires et résolution.
- StackLearn : formations publiées par les administrateurs, QCM et scores individuels.
- Modules activables par configuration, sans conteneurs supplémentaires ; images Docker multiarchitecture.
- Le stockage de documents persistants et le changement de comptes imposent une sauvegarde et une procédure de migration (voir docs/DJANGO.md).

## [1.2.0] - 2026-12-03

### Ajouté

- Navigation directe par les étapes numérotées du ruban latéral, avec suivi automatique de la section visible.
- Espace unique de prévisualisation et d'amélioration IA, désormais placé avant la publication.
- Téléchargement de la dernière version IA sous forme de document HTML autonome.
- Fil de commentaires pour demander à l'IA une nouvelle révision à partir de la dernière version améliorée.
- Réglage administratif du nombre de blocs IA traités en parallèle.
- Tests automatisés du parcours d'import, des révisions IA, du cache, du fallback OIDC et des réponses BookStack.

### Corrigé

- L'import final respecte maintenant la version IA sélectionnée au lieu de publier systématiquement l'original.
- La création d'une page dans un nouveau chapitre utilise correctement l'identifiant numérique retourné par BookStack.
- La destination demandée avant l'authentification OIDC est conservée après un échec puis une reconnexion.

### Sécurité

- Les routes IA n'acceptent plus d'URL, de modèle ou de clé API fournis par le navigateur ; seule la configuration administrateur est utilisée.
- Les documents temporaires sont isolés par session, expirent réellement et le cache possède une limite configurable.
- Le fallback local OIDC est désactivé par défaut et n'est disponible que pendant une fenêtre courte après un échec OIDC constaté.
- Le cache de la session est supprimé à la déconnexion.

## [1.1.0] - 2026-09-15

### Ajouté

- Support officiel d'un déploiement derrière reverse proxy avec préfixe d'URL, par exemple `/import-document`.
- Prise en charge des en-têtes `X-Forwarded-*` via `ProxyFix`, activable avec `TRUST_PROXY_HEADERS=true`.
- Génération correcte des URL OIDC publiques et de la Redirect URI derrière HTTPS/reverse proxy.
- Support des autorités de certification internes montées dans `./certs` et ajoutées au trust store du conteneur.
- Utilisation cohérente du bundle CA pour la découverte OIDC, l'échange du code contre un token et l'appel `userinfo`.

### Corrigé

- Liens HTML, ressources statiques et appels API JavaScript qui supposaient auparavant un déploiement à la racine `/`.
- Redirection après authentification OIDC ou fallback local afin de conserver le préfixe public.
- Test OIDC de l'administration afin qu'il utilise immédiatement l'état de la vérification TLS affiché dans l'interface.

### Sécurité

- Les certificats locaux placés dans `certs/` sont ignorés par Git et par le contexte de build Docker afin d'éviter leur inclusion accidentelle dans l'image.
- `verify_tls` reste activé par défaut ; les PKI internes doivent être ajoutées au magasin de confiance plutôt que contournées avec `verify=False`.

## [1.0.0] - 2026-08-31

### Ajouté

- Import DOCX, PDF, Markdown, HTML, TXT et ZIP vers BookStack.
- Structure ZIP vers chapitres, OCR Tesseract et prévisualisation.
- Amélioration IA OpenAI-compatible et requêtes JSON personnalisées.
- Administration persistante, découverte des modèles et diagnostic détaillé.
- Chiffrement des secrets, mot de passe administrateur modifiable, CSRF et nettoyage HTML.
- Interface responsive, notifications intégrées et suivi de progression.
- Exécution de production avec Waitress et Docker.
