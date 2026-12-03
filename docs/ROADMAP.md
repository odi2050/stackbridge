# Feuille de route StackBridge 1.2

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

## Validation de déploiement

1. Installer l'image `1.2.0` sur un environnement de recette.
2. Vérifier la connexion BookStack et charger un livre de test.
3. Tester un document original, sa version IA, une révision commentée et son téléchargement.
4. Importer successivement l'original puis la version IA et comparer les pages BookStack.
5. Tester une archive ZIP créant un nouveau chapitre.
6. Si OIDC est activé, vérifier le callback, le sous-chemin éventuel et l'accès de secours après une panne simulée.
