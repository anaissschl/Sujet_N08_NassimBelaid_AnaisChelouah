# Architecture de l'application web — état intégré de l’étape 03

## Choix techniques

Application monolithique modulaire en Python/Flask, templates Jinja2, Bootstrap local et JavaScript natif, persistance SQLite via SQLAlchemy. Ce choix réduit la complexité du mini-projet : pas de SPA, de microservice IA ou de serveur de base de données séparé requis à ce stade.

## Arborescence de référence

```text
SecuriteLogicielle-mini-projet/
├── ai/                         # Étapes 01 et 02, à préserver
│   ├── models/
│   ├── notebooks/
│   ├── reports/
│   ├── src/
│   └── requirements.txt
├── web/
│   ├── app/
│   │   ├── __init__.py           # create_app(), index, init-db, create-admin
│   │   ├── config.py
│   │   ├── extensions.py
│   │   ├── models/              # User, Role, AuthSession
│   │   ├── security/            # passwords, encryption, headers, errors, permissions, sessions
│   │   ├── modules/
│   │   │   ├── auth/
│   │   │   ├── mfa/
│   │   │   ├── evaluation/
│   │   │   └── admin/
│   │   ├── templates/           # base, index, components, errors et modules
│   │   └── static/              # css, js, images, vendor/bootstrap
│   ├── tests/
│   ├── instance/               # local, ignoré
│   ├── .venv/                  # local, ignoré
│   ├── .env                    # local, ignoré
│   ├── .env.example
│   ├── requirements.txt
│   ├── README.md
│   ├── run.py                   # CLI et point d’entrée WSGI
│   └── run_local.py             # HTTP local
└── docs/
```

L'arborescence résume la structure intégrée. Les dossiers locaux instance et .venv ainsi que .env restent hors Git.

## Application Factory

`run.py` appelle `create_app()` dans `app/__init__.py`. La factory charge les variables d'environnement, applique Config puis les surcharges de test, vérifie les clés, crée le dossier instance, initialise les extensions, enregistre les protections et les quatre Blueprints, puis expose la page d'accueil et les commandes `init-db` (création/migration SQLite) et `create-admin` (création hors HTTP). `run_local.py` configure le mode HTTP de développement avant d’appeler la factory.

`create_app(test_config)` permet de créer une application isolée avec SQLite en mémoire ou sur fichier temporaire sans utiliser la base réelle.

| Extension | Rôle |
|---|---|
| `db` | ORM et transactions |
| `login_manager` | Identité, sessions, user_loader |
| `csrf` | Protection CSRF globale |
| `limiter` | Limitation des routes par IP et, pour l’authentification, par compte |

## Modules fonctionnels

| Module | Responsabilité actuelle | Préfixe |
|---|---|---|
| auth | Inscription, connexion, profil, déconnexion | /auth |
| mfa | Configuration et vérification TOTP | /mfa |
| evaluation | Formulaire, résultat simulé et recommandations | /evaluation |
| admin | RBAC et gestion des comptes USER | /admin |

Chaque Blueprint possède son `__init__.py`, ses `routes.py`, `forms.py`, `services.py` selon besoin. Les routes traitent HTTP ; les formulaires valident les entrées ; les services portent la logique métier. Les modules réutilisent les extensions, modèles et utilitaires communs, avec des contrats partagés explicites : `permissions.py` pour l’accès et `auth_sessions.py` pour la révocation.

## Flux de traitement

```mermaid
flowchart TD
    B[Navigateur] --> F[Flask : routes et protections]
    F --> A[Auth et MFA]
    F --> R[Administration et RBAC]
    F --> E[Evaluation]
    A --> D[(SQLite : users + auth_sessions)]
    R --> D
    E --> P[RBAC et vérification de session]
    P --> D
    E -. Etape 04 .-> I[Pipeline IA en mémoire]
    I --> E
    E --> B
```

Le flux d'évaluation ne persiste pas les mots de passe dans SQLite. Le pipeline IA est représenté comme cible future, pas comme composant déjà connecté.

## Limites actuelles

Les quatre modules métier sont intégrés. Les cookies Flask sont signés (pas chiffrés) ; les jetons de session sont vérifiés côté serveur et seuls leurs hash sont persistés. SQLite et le limiteur en mémoire conviennent au développement local. Le véritable modèle IA, le déploiement TLS/WSGI et l’exploitation multiprocessus restent hors périmètre de l’étape 03. Voir [contrats](CONTRATS_WEB.md) et [sécurité](SECURITE_WEB.md).


## Raccordements importants

| Fichier | Responsabilité |
|---|---|
| `security/auth_sessions.py` | Jetons, expiration, révocation et création PENDING conditionnelle sur `auth_epoch` |
| `security/permissions.py` | Autorisation privée et ADMIN ; décisions réutilisées par la navigation |
| `modules/auth/login_service.py` | Premier facteur, instantané du hash et de la version du compte |
| `modules/auth/cli.py` | Provisionnement ADMIN réservé au terminal |
| `modules/mfa/services.py` | Enrôlement et consommation atomique du TOTP et de la session partielle |
| `modules/admin/services.py` | Lecture projetée, statut + incrément de version + révocation transactionnelle |
| `modules/evaluation/services.py` | Simulation explicite, catalogue de conseils, indisponibilité en production |
| `security/session_schema.py` | Migration locale de la colonne `auth_epoch` |

Voir les [contrats](CONTRATS_WEB.md) pour les routes et les [tests](TESTS_WEB.md) pour les garanties vérifiées.
