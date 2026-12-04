# Guide de développement en binôme — après intégration

## Historique Git

Les lots `feat/auth-mfa` (authentification, MFA, sessions, profil) et `feat/evaluation-rbac` (évaluation, RBAC, administration, confidentialité) ont été fusionnés dans `feat/web-foundation`. Le commit de fusion communiqué est `195b278`. Les corrections 3.3.2 à 3.3.7 sont documentées dans [JOURNAL_INTEGRATION_WEB.md](JOURNAL_INTEGRATION_WEB.md). La branche de corrections proposée était `feat/web-integration` ; vérifier la branche et les commits réels avant toute opération.

## Règles de travail

- Conserver les étapes 01 et 02 dans `ai/` ; pas de réentraînement ni zxcvbn dans l'application.
- Avant une modification, lire les fichiers réels et les contrats, identifier les dépendances et définir les tests. Coordonner les changements de fichiers partagés.
- Commits courts et cohérents, avec journal fichier par fichier. Ne pas utiliser `git add .` sans vérifier les fichiers ; ne jamais commiter `.env`, bases ou secrets.
- Exécuter tests ciblés, suite complète et `pip check`. Ne pas affaiblir les assertions de sécurité pour rendre les tests verts.

## Clôture de l'étape 03

```powershell
git status
git branch --show-current
git log --oneline -8
git fetch origin
```

Valider le commit documentaire et pousser la branche courante. En binôme, confirmer la branche de destination (`feat/web-foundation` si les corrections ont été faites séparément, puis `main` si c'est la convention retenue). Ouvrir une pull request ou effectuer une fusion contrôlée ; vérifier que le commit de clôture est bien présent sur la branche de référence et que la suite de 504 tests réussit. Ne pas écraser les modifications d'un autre membre ni pousser de force. Aucun SHA de clôture n'est connu avant cette opération.

## Étape suivante

Créer une branche dédiée à l'étape 04 à partir de la version finale approuvée, par exemple `feat/ai-integration`. Consulter [INTEGRATION_IA.md](INTEGRATION_IA.md), examiner les quatre fichiers IA réels, décider des versions et du contrôle de prudence avant de modifier le service d'évaluation. Le modèle ne doit jamais recevoir une valeur qui sera conservée ou journalisée. L'intégration IA reste à réaliser.
