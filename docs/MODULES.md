# Modules StackBridge 2.1

Les outils partagent les sessions Django et les documents convertis, sans serveur ou file de tâches supplémentaire. La liste `STACKBRIDGE_MODULES=flow,ai,collab,learn` active les outils individuellement ; une route désactivée renvoie 404. Le module historique d'import reste accessible.

## StackFlow — Éditeur visuel

Depuis StackFlow, créer un workflow visuel. Ajouter des blocs, les déplacer à la souris ou au clavier, relier leurs sorties en sélectionnant les cibles ou en cliquant sur les blocs. Un modèle est sauvegardé et ses exécutions utilisent un instantané.

| Bloc | Action |
|---|---|
| Départ et fin | Définissent les limites du graphe |
| Validation humaine | Pause et note de validation |
| Résumé IA / Mots-clés IA / Question IA | Analyse du document original avec le modèle administrateur |
| Condition automatique | Teste la présence d'un texte dans le document ou le dernier résultat IA ; sortie Oui/Non |
| Décision humaine | Demande une sortie Oui/Non |

Le moteur vérifie l'accessibilité de tous les blocs, les connexions nécessaires et l'absence de cycles (25 blocs maximum). Après validation ou lancement d'un bloc, il enchaîne les blocs automatiques, jusqu'à une validation humaine, une fin ou une limite de traitement ; un appel IA maximum par requête. En cas d'échec, la progression acquise est conservée et le bloc peut être relancé. Un verrou protège l'exécution concurrente ; récupération disponible après dix minutes si le processus a été interrompu. Le journal conserve les blocs, les décisions et les résultats IA.

Les workflows linéaires 2.0 restent utilisables. Cliquez sur **Éditer le graphe** pour convertir un modèle historique ; les exécutions précédentes ne changent pas. Les boucles, cron, webhooks, connecteurs génériques, publication BookStack automatique et file de tâches distribuée ne sont pas inclus. L'import reste une action explicite dans StackBridge.

## StackAI — RAG multi-documents

Les analyses individuelles (résumé, mots-clés, question) sont conservées. Dans **Bibliothèque RAG**, indexer la version originale ou IA de ses documents. L'index en SQLite contient des passages avec recouvrement, version, date et vecteurs éventuels. Une modification du document rend son index obsolète et impose la réindexation.

- Sélectionner jusqu'à 20 documents actualisés et poser une question ; indexation groupée de 5 documents maximum.
- Recherche BM25 locale ; embeddings sémantiques facultatifs via API OpenAI-compatible et fusion de classement. Si le service d'embeddings est absent ou indisponible, la recherche lexicale fonctionne.
- Les passages les mieux classés sont envoyés au LLM configuré dans Administration, avec un budget borné et des identifiants [S1], [S2], etc. Le résultat cite les extraits effectivement fournis ; vérifier les affirmations du modèle.
- L'historique contient les réponses et leurs sources. Les réponses dérivées d'un document supprimé sont supprimées. Les index et réponses peuvent également être retirés manuellement.
- Les documents privés sont limités au propriétaire. Les partages StackCollab ne confèrent pas un droit d'envoyer le contenu au fournisseur IA.

L'indexation est limitée aux 160 000 premiers caractères textuels par document, sans les images, et les requêtes à 1 000 caractères. Les traitements sont synchrones : adapter la charge et les délais du proxy. Pour un corpus volumineux, prévoir un service dédié et une file de tâches ; SQLite n'est pas un moteur vectoriel à grande échelle.

### Embeddings

Les variables suivantes sont facultatives, exemple d'un service interne compatible avec l'endpoint OpenAI `/embeddings` :

```dotenv
RAG_EMBEDDING_URL=http://ollama:11434/v1
RAG_EMBEDDING_MODEL=nomic-embed-text
RAG_EMBEDDING_API_KEY=
```

Le nom DNS et le modèle doivent exister dans votre infrastructure. Si l'URL est vide, le fournisseur IA administrateur est utilisé ; si le modèle d'embeddings est vide, seul BM25 est utilisé. Utiliser TLS vérifié en production. La clé IA existante est réutilisée uniquement pour la même URL, jamais pour un fournisseur distinct. Réindexer après changement de modèle ou d'URL. Ne pas transmettre de données sensibles à un fournisseur non approuvé. Le service d'embeddings n'est pas fourni automatiquement par Docker.

## StackCollab — Coédition

Le propriétaire ouvre une discussion sur un document et partage avec l'identifiant ou l'e-mail exact d'un compte existant actif. Il choisit **lecture/commentaire** ou **coédition**, et peut modifier ou retirer l'accès à tout moment. Les droits sont contrôlés côté serveur lors de chaque synchronisation.

Le propriétaire crée un brouillon collaboratif autonome à partir du texte de la version sélectionnée. Les éditeurs travaillent simultanément en texte/Markdown dans ce même brouillon. Une synchronisation toutes les 2,5 secondes indique les participants présents, et la sauvegarde automatique compare les révisions pour fusionner les changements indépendants. Lorsqu'un même passage est modifié de façon incompatible, les deux versions sont conservées dans l'interface : adopter le serveur ou éditer manuellement la fusion et la confirmer. Les modifications locales ne sont pas écrasées silencieusement.

L'historique conserve les 80 dernières révisions ; le propriétaire peut restaurer un état en créant une nouvelle révision. **Exporter comme nouveau document** produit un document StackBridge assaini à partir du Markdown courant, sans écraser les images, la mise en page ou la version originale du document source. Taille maximale du brouillon : 100 000 caractères. Les anciens partages sont en lecture seule jusqu'à ce que le propriétaire autorise explicitement la coédition.

Cette édition synchronisée utilise HTTP et des révisions, pas un CRDT riche de type Google Docs. Les conflits superposés nécessitent une intervention, et les brouillons n'éditent pas le DOCX/PDF ou les pages BookStack à la volée. Aucun envoi de mail ni synchronisation BookStack automatique.

## StackLearn

Un administrateur crée un cours textuel et un QCM (1 à 25 questions), avec une question par ligne :
```text
Quel protocole fournit le contrôle d'accès réseau ? | DNS | 802.1X | SNMP | NTP | 2
```
Les quatre choix doivent être distincts ; l'index final 1 à 4 désigne la réponse correcte. Un brouillon est privé ; le créateur le publie explicitement à tous les comptes de l'instance ou le retire du catalogue. Les apprenants consultent le cours, répondent à toutes les questions et obtiennent un score calculé côté serveur. Historique individuel des tentatives. Pas d'affectation par groupe, de LMS/SCORM ni de certification dans cette version.

## Stockage et droits

L'accès aux workflows et analyses est privé. Les documents de collaboration sont visibles uniquement au propriétaire et aux comptes invités ; les formations publiées sont accessibles à tous les comptes authentifiés. Désactiver un module ne supprime pas ses données. Supprimer un document supprime ses workflows, analyses, index, réponses sourcées, partages, brouillons et commentaires associés ; les événements d'import BookStack demeurent. Sauvegarder la base et la configuration avec leurs clés. SQLite convient à une instance peu concurrente ; mesurer la charge avant généralisation.

La migration de 2.0 à 2.1 est additive et conserve les modèles historiques ainsi que les partages (en lecture seule par défaut). Le conteneur applique la migration automatiquement au démarrage.
