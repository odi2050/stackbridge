# Feuille de route StackBridge

Cette feuille de route couvre les demandes de correction et d'évolution du parcours d'import.

| Priorité | Sujet | Critère d'acceptation | État |
| --- | --- | --- | --- |
| P0 | Version IA importée dans BookStack | Le choix « Version IA » publie le HTML amélioré, document par document et en sélection groupée. | Terminé |
| P0 | Création de chapitres | Une page destinée à un nouveau chapitre utilise l'identifiant numérique retourné par BookStack. | Terminé |
| P1 | Navigation latérale | Chaque étape numérotée mène à sa section et l'étape visible est mise en évidence. | Terminé |
| P1 | Placement de l'amélioration IA | Les actions IA sont regroupées avec la prévisualisation, juste avant la publication. | Terminé |
| P1 | Téléchargement | La fenêtre d'aperçu permet de télécharger la dernière version IA en HTML autonome. | Terminé |
| P1 | Commentaires de révision | Un fil de commentaires renvoie la dernière version IA au modèle et affiche l'historique de la session. | Terminé |
| P1 | Sécurité du cache et de l'IA | Les aperçus sont privés, expirent, le cache est borné et les secrets IA restent côté serveur. | Terminé |
| P1 | Contrôle qualité | Les parcours critiques sont couverts par des tests exécutés avant la construction Docker. | Terminé |
| P2 | Validation sur une instance réelle | Tester l'import d'un corpus DOCX/PDF/ZIP et les révisions avec les services BookStack et IA de production. | À valider au déploiement |

## Vérification de la version 2.2 en recette

1. Démarrer le socle avec les seuls modules à valider et attribuer les permissions de groupe.
2. Ouvrir un compte ordinaire, vérifier le chargement automatique des livres et publier un document avec sa version IA.
3. Vérifier la connexion d’un administrateur local et d’un administrateur OIDC, puis retirer le droit StackLearn et contrôler le menu et l’URL directe.
4. Exécuter un workflow sur une page, poser une question sur plusieurs pages, répondre à un commentaire et générer un cours depuis BookStack.
5. Contrôler que la purge supprime les documents convertis selon la configuration et conserve les événements d’import.
