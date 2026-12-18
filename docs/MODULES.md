# Modules StackBridge 2.2

Les outils exploitent les pages déjà présentes dans BookStack. Le sélecteur commun charge les livres et les pages disponibles. Vous pouvez filtrer par livre ou par titre. Les résultats suivent les droits BookStack du jeton utilisé.

## Activation et droits

L’image `odi2050/stackbridge:latest` contient le socle d’import. Chaque extension est disponible dans une image de la forme `odi2050/stackbridge:<module>-<version>`. Le script `scripts/install-module.sh` extrait le module dans le dossier monté par Compose. Il réutilise une image locale créée avec `docker load` lorsque le registre est inaccessible. StackBridge charge uniquement les modules installés, activés et de la même version que le socle. Redémarrez ou recréez le conteneur après installation ou changement de sélection.

Dans **Comptes et droits**, attribuez les permissions aux groupes ou aux comptes. Les permissions individuelles et les permissions héritées des groupes sont cumulatives.

| Permission | Effet |
|---|---|
| Utiliser StackFlow | Accès aux workflows et à leurs exécutions. |
| Utiliser StackAI | Analyse des pages et exécution des blocs IA de StackFlow. |
| Utiliser StackCollab | Lecture des discussions et envoi avec un jeton personnel. |
| Utiliser StackLearn | Génération et consultation de cours, publication de ses propres cours et QCM. |
| Administrer StackBridge | Gestion complète des paramètres, des comptes et des droits. |

Un module refusé est absent du menu. Ses URL directes renvoient 404. La désactivation d’un module conserve ses données. Pour désinstaller ses fichiers, retirez-le de `STACKBRIDGE_MODULES`, supprimez son dossier d’installation puis recréez le conteneur.

## StackFlow

Créez un graphe visuel, puis sélectionnez un workflow et une page BookStack. Une exécution enregistre la définition du graphe, référence la page par son identifiant et relit son contenu lors de la reprise.

| Bloc | Action |
|---|---|
| Validation humaine | Suspend l’exécution jusqu’à la validation d’un utilisateur. |
| Résumé, mots-clés ou question | Analyse le texte de la page avec le fournisseur IA configuré. Le bloc requiert StackAI et son droit d’accès. |
| Condition automatique | Cherche une expression dans la page ou le dernier résultat IA et emprunte la branche correspondante. |
| Décision humaine | Demande un choix Oui ou Non. |

Le démarrage exécute les premiers blocs automatiques. Une requête traite jusqu’à cinq blocs et un appel IA. La progression et le journal permettent de reprendre le workflow après un échec. La récupération d’un bloc interrompu est disponible après dix minutes. Le moteur valide un graphe de 25 blocs maximum avec des branches sans boucle.

## StackAI

Pour un résumé ou des mots-clés, cochez une page. Pour une question, cochez jusqu’à dix pages dans les résultats affichés. StackAI lit la version BookStack actuelle, classe les passages par pertinence lexicale et renvoie une réponse accompagnée de liens vers les pages. La réponse et les passages utilisés restent dans le traitement de la requête. La portée d’une analyse dépend du budget de contexte de l’IA. Pour ajouter le classement sémantique aux résultats lexicaux, renseignez `RAG_EMBEDDING_MODEL` et, pour un fournisseur distinct, `RAG_EMBEDDING_URL` et `RAG_EMBEDDING_API_KEY` dans `.env`.

## StackCollab

Sélectionnez une page pour retrouver ses commentaires actifs, archivés et leurs réponses. Les commentaires affichés viennent de BookStack 25.11 ou supérieur. Avec un jeton API **personnel** autorisé à commenter, ajoutez un commentaire ou répondez à un fil. BookStack enregistre le message sous l’identité du propriétaire du jeton.

## StackLearn

Sélectionnez une page BookStack et cliquez sur **Générer le cours**. Le modèle produit le texte et des QCM, puis enregistre un brouillon privé. Après relecture, son créateur peut publier le cours dans le catalogue. Le cours ne s’ouvre que si l’apprenant peut encore lire la page source avec son jeton BookStack. Les tentatives et leurs scores sont enregistrés pour l’apprenant.

## Identité et accès aux pages

L’activation du module et la permission StackBridge contrôlent l’entrée dans l’outil. Le jeton BookStack contrôle les pages. Le jeton personnel des modules reste en mémoire côté serveur pendant huit heures au maximum, jusqu’à son retrait, la déconnexion ou le redémarrage du service. Le jeton de lecture partagé, facultatif, expose à tous les utilisateurs autorisés à un module les pages que son compte BookStack peut lire. Choisissez un compte de lecture aux droits adaptés et laissez cette option vide si les droits doivent rester strictement individuels.
