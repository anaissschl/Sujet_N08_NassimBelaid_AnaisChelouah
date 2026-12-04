# SécuLog — Application web

Étape 03 : application web intégrée et validée localement (504 tests réussis et recette graphique confirmée le 4 décembre 2026). L'étape 04 doit remplacer le simulateur par le Random Forest déjà entraîné. Aucun calcul réel IA n'est effectué actuellement.

## Installation et démarrage (Windows / PowerShell)

Depuis la racine du dépôt, réutiliser l'environnement existant s'il fonctionne :

```powershell
python -m venv web/.venv
.\web\.venv\Scripts\python.exe -m pip install -r web/requirements.txt
.\web\.venv\Scripts\python.exe -m pip check
```

Si `web/.env` n'existe pas, suivre [Installation](../docs/INSTALLATION_WEB.md) pour générer des clés uniques. Ne jamais écraser les clés d'une base existante. Sauvegarder une ancienne base avant `init-db` (migration `auth_epoch`).

```powershell
cd web
.\.venv\Scripts\python.exe -m flask --app run init-db
.\.venv\Scripts\python.exe -m pytest tests -q
# Seulement si un nouvel ADMIN est nécessaire :
.\.venv\Scripts\python.exe -m flask --app run create-admin
.\.venv\Scripts\python.exe run_local.py --scenario medium
```

Ouvrir http://127.0.0.1:5001. Le serveur est lié à la boucle locale ; `--port 5002` permet de changer de port. Sans `--scenario`, le simulateur est désactivé. Le MFA est obligatoire pour USER et ADMIN ; la création CLI ne fournit pas de session.

## Fonctionnalités et sécurité

- Inscription publique USER, connexion Argon2id, configuration et vérification TOTP, profil et déconnexion POST/CSRF.
- Sessions serveur PENDING (5 min) puis AUTHENTICATED (30 min), rotation du jeton, révocation et protection anti-rejeu.
- RBAC côté serveur ; ADMIN consulte, désactive et réactive les comptes USER. La réactivation ne restaure aucune ancienne session.
- Évaluation simulée avec recommandations et confidentialité ; aucune persistance du mot de passe évalué.

HTTP est réservé à la boucle locale. En déploiement futur, utiliser un serveur WSGI (`run:app` depuis `web/`), TLS valide, cookies Secure, CSRF strict et stockage de quotas approprié. Voir [Installation](../docs/INSTALLATION_WEB.md). Le déploiement n'est pas réalisé.

## Documentation de référence

Consulter [l'index racine](../README.md#documentation), le [bilan](../docs/BILAN_ETAPE_03.md), les [contrats](../docs/CONTRATS_WEB.md), les [tests](../docs/TESTS_WEB.md), la [recette](../docs/RECETTE_FONCTIONNELLE_WEB.md) et le [journal](../docs/JOURNAL_INTEGRATION_WEB.md). Les rapports des lots [auth/MFA](../docs/auth-mfa/README.md) et [évaluation/RBAC](../docs/evaluation-rbac/README.md) sont conservés comme historique. Pour le travail restant : [intégration IA](../docs/INTEGRATION_IA.md).
