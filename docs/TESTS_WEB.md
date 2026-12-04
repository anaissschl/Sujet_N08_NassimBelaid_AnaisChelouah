# Tests et validation — étape 03 intégrée

## Résultats communiqués

| Jalon | Cas | Réussis | Échecs |
|---|---:|---:|---:|
| Fusion 195b278 | 463 | 415 | 48 |
| 3.3.2 — RBAC | 469 | 463 | 6 |
| 3.3.3 — Tests adaptés | 469 | 469 | 0 |
| 3.3.4 — Révocation et concurrence | 477 | 477 | 0 |
| 3.3.5 révisée — HTTP local / HTTPS futur | 483 | 483 | 0 |
| 3.3.6 — Commande ADMIN et parcours | 498 | 498 | 0 |
| 3.3.7 — Interfaces | 504 | 504 | 0 |

Résultats rapportés par l'utilisateur ; certains totaux intermédiaires (469, 498) correspondent aux suites prévues dont la réussite a été confirmée. Les **504 tests Flask** et la recette graphique réelle ont été explicitement validés le 4 décembre 2026. La phase 3.3.8 n'ajoute ni ne supprime de test. Aucun pourcentage de couverture de code n'a été mesuré ici.

## Reproduire

Depuis `web/` :

```powershell
.\.venv\Scripts\python.exe -m pytest tests --collect-only -q
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m pip check
```

La collecte et la suite doivent retrouver 504 cas, zéro échec. `pip check` vérifie la cohérence des dépendances, pas leur absence de vulnérabilités. Si une variable d'environnement locale perturbe les tests, utiliser un terminal dédié et les fixtures, jamais désactiver une protection de production.

## Inventaire par famille

| Famille | Fichiers (dans `web/tests/`) |
|---|---|
| Socle, modèles et contrats | `test_foundation.py`, `test_models.py`, `test_contracts.py`, `test_security.py`, `test_templates.py` |
| Inscription et premier facteur | `test_auth_forms.py`, `test_auth_services.py`, `test_auth_routes.py`, `test_auth_security.py`, `test_auth_rate_limit.py`, `test_auth_ui.py`, `test_auth_login.py` |
| MFA | `test_mfa_setup.py`, `test_mfa_activation.py`, `test_mfa_verification.py`, `test_mfa_replay.py` |
| Sessions et profil | `test_session_model.py`, `test_session_lifecycle.py`, `test_logout.py`, `test_profile.py`, `test_rate_limit_policy.py`, `test_auth_integration.py` |
| Permissions et administration | `test_rbac.py`, `test_navigation.py`, `test_admin.py`, `test_admin_services.py`, `test_admin_status.py`, `test_admin_session_integration.py`, `test_create_admin.py` |
| Évaluation et confidentialité | `test_evaluation.py`, `test_evaluation_routes.py`, `test_evaluation_privacy.py` |
| HTTP local, HTTPS simulé et parcours réels | `test_run_local.py`, `test_local_csrf_integration.py` |
| Interfaces | `test_ui_harmonization.py` |

`test_auth.py` est un fichier historique présent dans l'arborescence ; la collecte Pytest fait autorité pour les cas exécutés.

## Isolation et garanties

`conftest.py` utilise des clés et comptes synthétiques, SQLite en mémoire et `ServerSessionTestClient` (dérivé de FlaskLoginClient) pour les identités simulées avec une session serveur. Certains tests utilisent SQLite sur disque temporaire pour la concurrence et la confidentialité. Les scénarios d'intégration passent par les vrais formulaires, Argon2id et TOTP ; les routes de test et simulations d'identité ne sont pas exposées dans l'application normale. CSRF reste actif.

Les tests vérifient les refus directs, le MFA obligatoire, le rejeu TOTP, les expirations, la révocation des sessions et les courses avec l'administration, les erreurs CSRF, les trois résultats simulés, les projections SQL et l'absence de traces de valeurs évaluées dans le périmètre observé. La recette graphique réelle a été validée ; voir [Recette](RECETTE_FONCTIONNELLE_WEB.md).

## Limites

Les tests Flask HTTPS simulent le schéma et le Referer ; ils ne valident pas un serveur TLS, un proxy de production ou le navigateur HTTPS réel. Les contrôles de confidentialité ne garantissent pas l'effacement physique de la mémoire ni le comportement de toutes les extensions navigateur ou de la télémétrie. Les résultats de robustesse sont fictifs ; les tests de l'étape 04 devront valider le vrai pipeline sans réduire les garanties précédentes. Les 504 cas ne constituent ni une certification de sécurité ni une preuve de couverture exhaustive.
