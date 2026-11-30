# Guide de développement en binôme

## Organisation Git

Les étapes 01 et 02 sont conservées dans ai/. Le socle commun est préparé sur `feat/web-foundation` puis validé avant fusion dans `main`. Les branches `feat/auth-mfa` et `feat/evaluation-rbac` doivent être créées à partir du même commit de main après cette fusion. À la date de rédaction, la fusion et les deux branches individuelles restent à créer (phase 3.0.12).

Après validation et fusion du socle, chaque membre actualise son dépôt :

```powershell
git switch main
git pull --ff-only origin main
# Membre A :
git switch -c feat/auth-mfa
git push -u origin feat/auth-mfa
```

Membre B : remplacer `feat/auth-mfa` par `feat/evaluation-rbac`. Si la branche existe déjà sur GitHub, la récupérer avec `git fetch origin` puis `git switch --track origin/nom-de-branche` au lieu de la recréer. Avant toute opération, vérifier git status. Ne pas pousser de secrets, de base locale ni de modifications IA non prévues.

## Lot A — Authentification, MFA, sessions

- Implémenter inscription et connexion, en réutilisant User et les utilitaires Argon2id.
- Implémenter activation TOTP, QR code local, vérification, protection contre le rejeu et expiration de l'état partiel.
- Implémenter les sessions sécurisées, profil et déconnexion ; vérifier la révocation des sessions et convenir du mécanisme avec le lot B.
- Développer interfaces, contrôles serveur, limites de tentatives, tests et documentation.

Propriété : modules/auth, modules/mfa, templates/auth, templates/mfa, components/nav_auth.html, CSS/JS propres et tests/test_auth.py, test_mfa.py, test_sessions.py. Une page privée de test suffit pour valider la connexion sans dépendre de l'évaluation.

## Lot B — Évaluation, RBAC, administration

- Développer le formulaire d'évaluation, l'affichage du niveau et des recommandations ; préparer le contrat de service.
- Utiliser des réponses fictives explicites en test/développement uniquement, sans algorithme concurrent ni modèle IA durant l'étape 03.
- Implémenter permissions et routes protégées, liste des comptes USER, activation/désactivation et navigation adaptée ; prévoir une création locale contrôlée du premier ADMIN en coordination avec le lot A.
- Garantir la confidentialité de l'évaluation, tester les accès et documenter.

Propriété : modules/evaluation, modules/admin, templates/evaluation, templates/admin, components/nav_evaluation.html, CSS/JS propres, tests/test_evaluation.py, test_rbac.py, test_privacy.py. Les fixtures user_client/admin_client permettent de travailler avant la disponibilité du MFA réel.

## Fichiers partagés

app/__init__.py, config.py, extensions.py, models/, security/, base.html, navbar.html, main.css, conftest.py et requirements.txt : coordonner toute modification avant de la réaliser. Les routes d'un Blueprint sont importées dans son propre __init__.py après déclaration du Blueprint ; ne pas modifier la factory pour chaque route. Consulter [les contrats](CONTRATS_WEB.md). Une modification de schéma ou de contrat nécessite un accord commun et des tests correspondants.

## Cycle de travail

1. Créer un petit lot fonctionnel (route, service, interface, tests).
2. Vérifier les tests concernés puis l'ensemble de la suite (`python -m pytest tests -q` depuis web/).
3. Examiner `git diff` et `git status`, ajouter les fichiers ciblés, commiter et pousser.
4. Documenter les nouvelles règles et décisions ; demander une revue du binôme avant fusion.

Exemples de commits : `feat(auth): implement registration`, `feat(mfa): verify TOTP codes`, `feat(evaluation): create evaluation form`, `feat(rbac): enforce admin permissions`, `test: cover access control`.

## Critères de fin de l'étape 03

Les deux lots sont fonctionnels, cohérents graphiquement et fusionnés. Les parcours complets et leurs erreurs sont testés : inscription, MFA, connexion, évaluation fictive explicite, administration et déconnexion. Les accès directs non autorisés sont refusés ; les mots de passe évalués ne laissent pas de traces persistantes. La documentation reflète le code, les tests passent, les données sensibles restent hors Git. Les mocks ne sont pas disponibles en déploiement réel. Le socle n'est pas une application de production tant que l'intégration IA et la validation finale n'ont pas été réalisées.
