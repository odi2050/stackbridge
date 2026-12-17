# Modules StackBridge 2

Les outils partagent les sessions Django et les documents convertis, sans serveur ou file de tâches supplémentaire. La liste `STACKBRIDGE_MODULES=flow,ai,collab,learn` active les outils individuellement ; une route désactivée renvoie 404. Le module historique d'import reste accessible.

## StackFlow

Créer un modèle avec un nom et entre 1 et 12 étapes (une par ligne). Inscrire `@resume` sur une ligne pour déclencher une analyse de résumé StackAI. Exemple :
```text
Vérifier la procédure
@resume
Contrôler le résumé
Valider avant import
```
Lancer le modèle sur un de ses documents. Chaque exécution conserve une copie des étapes. Valider chaque étape ou déclencher explicitement le résumé. En cas d'échec IA, la progression ne change pas. Le journal contient la date, la note et le lien vers le résultat. Annulation possible avant la fin. L'import BookStack reste une action explicite dans StackBridge ; pas de publication automatique, déclenchement planifié, workflow graphique ou connecteur arbitraire.

## StackAI

Choisir un de ses documents, la version originale ou IA, puis résumé, mots-clés ou question. L'analyse utilise le fournisseur IA configuré dans Administration, compatible OpenAI ou format de requête personnalisé. Une question sélectionne les passages avec une recherche lexicale locale ; les autres opérations prennent le début du texte lorsque le document dépasse le budget de contexte. Les résultats indiquent la portée analysée, sans image et sans promesse de couverture exhaustive. Les réponses et le document associé sont conservés dans l'historique privé ; elles ne modifient pas le document ni BookStack. Ne pas transmettre de données sensibles à un fournisseur non approuvé. Ce n'est pas un moteur RAG multi-documents/vectoriel ; vérifier les réponses.

## StackCollab

Le propriétaire ouvre une discussion sur un document, partage avec l'identifiant ou e-mail exact d'un compte existant actif, puis peut retirer cet accès à tout moment. Les participants consultent l'aperçu texte (30 000 premiers caractères de la version sélectionnée) et ajoutent des commentaires. Le propriétaire peut résoudre les commentaires. Les commentaires et les partages persistent. Le partage ne donne pas les droits de modification, téléchargement, publication ou amélioration IA dans l'importateur. Aucun envoi de mail, édition simultanée ou synchronisation BookStack dans cette version.

## StackLearn

Un administrateur crée un cours textuel et un QCM (1 à 25 questions), avec une question par ligne :
```text
Quel protocole fournit le contrôle d'accès réseau ? | DNS | 802.1X | SNMP | NTP | 2
```
Les quatre choix doivent être distincts ; l'index final 1 à 4 désigne la réponse correcte. Un brouillon est privé ; le créateur le publie explicitement à tous les comptes de l'instance ou le retire du catalogue. Les apprenants consultent le cours, répondent à toutes les questions et obtiennent un score calculé côté serveur. Historique individuel des tentatives. Pas d'affectation par groupe, de LMS/SCORM ni de certification dans cette version. Ne publier que les contenus approuvés pour tous les comptes.

## Stockage et droits

L'accès aux workflows et analyses est privé. Les documents de collaboration sont visibles uniquement au propriétaire et aux comptes invités ; les formations sont privées en brouillon et accessibles à tous les comptes authentifiés après publication. Désactiver un module ne supprime pas ses données. Supprimer un document supprime ses workflows, analyses, partages et commentaires associés ; les événements d'import BookStack demeurent. Sauvegarder la base et la configuration avec leurs clés. SQLite convient à une première instance ; les opérations IA sont synchrones et leur latence dépend du fournisseur.
