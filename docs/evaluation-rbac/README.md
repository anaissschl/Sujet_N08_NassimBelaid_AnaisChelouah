# SécuLog — Évaluation, RBAC et administration

> Rapport historique du lot évaluation/RBAC avant intégration (240 tests). Les indisponibilités, fixtures et étapes de fusion décrites correspondent à cet état antérieur. L’étape 03 intégrée a désormais 504 tests validés et une recette graphique confirmée ; consulter [Bilan](../BILAN_ETAPE_03.md), [Contrats](../CONTRATS_WEB.md), [Tests](../TESTS_WEB.md) et [Journal](../JOURNAL_INTEGRATION_WEB.md) pour l’état actuel.

SécuLog est un mini-projet universitaire de sécurité logicielle. La branche `feat/evaluation-rbac` livre le lot évaluation, autorisations et administration de l’étape 03. Elle repose sur Flask, SQLite avec SQLAlchemy, Flask-Login, Flask-WTF, Flask-Limiter, Jinja2, Bootstrap local et JavaScript natif. Argon2id, Fernet et PyOTP font partie du socle. Pytest vérifie les parcours du lot et du socle.

Le lot `feat/auth-mfa` fournit les parcours de connexion, MFA, profil et déconnexion ainsi que la révocation durable des sessions. La branche courante peut être validée avec des identités synthétiques. La validation commune et l’intégration du modèle appartiennent à deux jalons ultérieurs.

## Parcours et architecture

```mermaid
flowchart LR
    Browser["Navigateur"] --> Routes["Routes Flask GET et POST"]
    Routes --> RBAC["Autorisations RBAC"]
    RBAC --> Eval["Évaluation simulée locale"]
    RBAC --> Admin["Administration des comptes USER"]
    RBAC --> SQL["SQLite, table users"]
    Admin --> SQL
    Routes --> Jinja["Rendu Jinja et navigation"]
    Jinja --> Browser
    Admin -. "Révocation transactionnelle à intégrer" .-> Sessions["Sessions du lot auth/MFA"]
    Sessions -. "Validation de l’identité à intégrer" .-> RBAC
    Eval -. "Adaptateur prévu à l’étape 04" .-> Model["Random Forest déjà entraîné"]
```

| Entrée | Fichiers responsables |
|---|---|
| Formulaire, validation et simulation | [modules/evaluation](../../web/app/modules/evaluation/) et [templates/evaluation](../../web/app/templates/evaluation/) |
| Liste, recherche et mutation administrative | [modules/admin](../../web/app/modules/admin/) et [templates/admin](../../web/app/templates/admin/) |
| Identité et navigation | [extensions.py](../../web/app/extensions.py), [permissions.py](../../web/app/security/permissions.py) et [composants Jinja](../../web/app/templates/components/) |
| Ressources locales | [CSS](../../web/app/static/css/), [JavaScript](../../web/app/static/js/) et [icônes](../../web/app/static/images/) |
| Validation | [tests](../../web/tests/) |

## Avancement du lot

| Tâche | État |
|---|---|
| 3.2.1 · RBAC | Validé dans le périmètre du lot |
| 3.2.2 · Service simulé | Validé, réservé au développement et aux tests |
| 3.2.3 · Formulaire d’évaluation | Soumission et validation vérifiées, contrôle visuel Edge à compléter |
| 3.2.4 · Résultats | Trois classes vérifiées, animation en navigateur à contrôler |
| 3.2.5 · Recommandations | Catalogue simulé vérifié |
| 3.2.6 · Interface d’administration | Accès et rendu vérifiés, contrôle visuel Edge à compléter |
| 3.2.7 · Consultation des comptes | Recherche, filtre, statistiques et pagination validés |
| 3.2.8 · Activation et désactivation | Mutation et transaction testées avec mock de révocation. Raccordement réel en attente. |
| 3.2.9 · Navigation | Visibilité et état courant vérifiés. Contrôle visuel et intégration du fragment auth à compléter. |
| 3.2.10 · Confidentialité | Vérifiée dans le périmètre applicatif testé. Navigateur et infrastructure finale à vérifier. |
| 3.2.11 · Tests fonctionnels et sécurité | **240 cas collectés et réussis**, y compris après inversion de l’ordre des fichiers |
| 3.2.12 · Documentation | Documents du lot disponibles dans ce dossier |

## Installer et lancer

Depuis la racine du dépôt, sous PowerShell. Réutiliser `web/.venv` si l’environnement existe déjà. Les validations de cette branche ont utilisé Python **3.14.0**.

```powershell
python -m venv web/.venv
.\web\.venv\Scripts\python.exe -m pip install -r web/requirements.txt
.\web\.venv\Scripts\python.exe -m pip check
```

Pour le **lancement normal en développement**, créer les clés locales selon le [guide d’installation](../INSTALLATION_WEB.md) et utiliser le modèle [.env.example](../../web/.env.example). Garder ces clés et la base locale hors de Git.

```powershell
Set-Location web
.\.venv\Scripts\python.exe -m flask --app run init-db
.\.venv\Scripts\python.exe run_local.py --scenario medium
```

Le serveur de développement écoute par défaut sur `http://127.0.0.1:5001`. L’accueil fonctionne sur cette branche. Les parcours privés nécessitent l’identité du lot auth/MFA une fois intégré. Pour les vérifier sur la branche seule, utiliser les fixtures ou, s’il existe localement, le script de prévisualisation facultatif.

## Lire la suite

- [Évaluation des mots de passe](EVALUATION_MOTS_DE_PASSE.md) · formulaire, catalogue et erreurs
- [Administration](ADMINISTRATION.md) · consultation et transaction de changement de statut
- [RBAC et navigation](RBAC_ET_NAVIGATION.md) · identité, permissions et liens
- [Confidentialité et sécurité](CONFIDENTIALITE_ET_SECURITE.md) · données temporaires, preuves et limites
- [Tests et validation](TESTS_ET_VALIDATION.md) · exécution isolée, traçabilité et prévisualisation
- [Guide d’intégration](GUIDE_INTEGRATION.md) · sessions réelles, HTTPS/CSRF et étape IA

Les contrats du socle restent dans [CONTRATS_WEB.md](../CONTRATS_WEB.md). Leurs révisions communes sont recensées dans le guide d’intégration.
