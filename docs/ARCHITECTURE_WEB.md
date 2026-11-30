# Architecture de l'application web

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
│   │   ├── __init__.py           # create_app(), index, init-db
│   │   ├── config.py
│   │   ├── extensions.py
│   │   ├── models/              # User, Role
│   │   ├── security/            # passwords, encryption, headers, errors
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
│   └── run.py
└── docs/
```

L'arborescence décrit la structure prévue après initialisation. Git ne conserve pas les répertoires vides ; les dossiers de templates des modules peuvent apparaître lors de leur développement.

## Application Factory

`run.py` appelle `create_app()` dans `app/__init__.py`. La factory charge les variables d'environnement, applique Config puis les surcharges de test, vérifie les clés, crée le dossier instance, initialise les extensions, enregistre les protections et les quatre Blueprints, puis expose la page d'accueil et la commande `init-db`.

`create_app(test_config)` permet de créer une application isolée avec SQLite en mémoire sans utiliser la base réelle.

| Extension | Rôle |
|---|---|
| `db` | ORM et transactions |
| `login_manager` | Identité, sessions, user_loader |
| `csrf` | Protection CSRF globale |
| `limiter` | Mécanisme de limitation, à appliquer aux routes |

## Modules fonctionnels

| Module | Responsabilité future | Préfixe |
|---|---|---|
| auth | Inscription, connexion, profil, déconnexion | /auth |
| mfa | Configuration et vérification TOTP | /mfa |
| evaluation | Formulaire, résultat et recommandations | /evaluation |
| admin | RBAC et gestion des comptes USER | /admin |

Chaque Blueprint possède son `__init__.py`, ses `routes.py`, `forms.py`, `services.py` selon besoin. Les routes traitent HTTP ; les formulaires valident les entrées ; les services portent la logique métier. Les modules réutilisent les extensions, modèles et utilitaires communs, sans dépendre des implémentations internes de l'autre lot.

## Flux de traitement

```mermaid
flowchart TD
    B[Navigateur] --> F[Flask : routes et protections]
    F --> A[Auth et MFA]
    F --> R[Administration et RBAC]
    F --> E[Evaluation]
    A --> D[(SQLite : users)]
    R --> D
    E -. Etape 04 .-> I[Pipeline IA en mémoire]
    I --> E
    E --> B
```

Le flux d'évaluation ne persiste pas les mots de passe dans SQLite. Le pipeline IA est représenté comme cible future, pas comme composant déjà connecté.

## Limites actuelles

Les Blueprints existent mais les routes métier sont à développer. Le socle utilise des sessions Flask signées (pas chiffrées), une base locale et un limiteur en mémoire. Le cycle de vie complet des sessions, le MFA obligatoire, le RBAC effectif et l'intégration IA feront l'objet des lots suivants. Voir [contrats](CONTRATS_WEB.md) et [sécurité](SECURITE_WEB.md).
