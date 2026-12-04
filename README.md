# SécuLog

Mini-projet de sécurité logicielle : conception et développement d'une application web sécurisée d'évaluation de la robustesse des mots de passe par intelligence artificielle.

## Avancement

- [x] Étape 01 — Préparation et analyse des données.
- [x] Étape 02 — Entraînement et évaluation du Random Forest.
- [x] Étape 03 — Application web : inscription, connexion, MFA, sessions, RBAC, évaluation simulée, administration, profil, déconnexion et interfaces harmonisées. **504 tests réussis et recette graphique réelle validée**, selon le retour du binôme (4 décembre 2026).
- [ ] Étape 04 — Intégration du modèle IA déjà entraîné.

L'étape 03 est terminée dans son périmètre de développement local, sous réserve du commit documentaire et de la fusion finale convenue par le binôme. L'évaluation reste **simulée** : le résultat dépend du scénario choisi, pas du mot de passe. Aucun déploiement HTTPS réel ni audit exhaustif de sécurité n'est revendiqué.

## Démarrage

Sous Windows / PowerShell, depuis la racine, pour une première installation :

```powershell
python -m venv web/.venv
.\web\.venv\Scripts\python.exe -m pip install -r web/requirements.txt
```

Créer `web/.env` avec ses propres clés selon [Installation](docs/INSTALLATION_WEB.md) si le fichier est absent. Ne jamais remplacer les clés existantes. Puis :

```powershell
cd web
.\.venv\Scripts\python.exe -m flask --app run init-db
# Facultatif : créer un nouvel administrateur si nécessaire.
.\.venv\Scripts\python.exe -m flask --app run create-admin
.\.venv\Scripts\python.exe run_local.py --scenario medium
```

Ouvrir http://127.0.0.1:5001. Le lanceur est réservé au développement sur la boucle locale, sans certificat. Utiliser des données fictives. `--scenario weak|medium|strong` sélectionne le résultat simulé ; sans option, le service est indisponible.

## Technologies

Python, Flask, SQLAlchemy/SQLite, Flask-Login, Flask-WTF, Flask-Limiter, Argon2id, Fernet, PyOTP, Jinja2, Bootstrap local, JavaScript natif et Pytest. Partie IA indépendante : scikit-learn, Random Forest et Joblib.

## Documentation

| Document | Utilité |
|---|---|
| [Bilan de l'étape 03](docs/BILAN_ETAPE_03.md) | État final, preuves, limites et critères de clôture |
| [Guide de reprise](docs/GUIDE_REPRISE_BINOME.md) | Reprendre le projet en binôme |
| [Installation](docs/INSTALLATION_WEB.md) | Environnement, secrets, base et création ADMIN |
| [Architecture](docs/ARCHITECTURE_WEB.md) | Modules, responsabilités et flux |
| [Contrats](docs/CONTRATS_WEB.md) | Routes, rôles, sessions et interface d'évaluation |
| [Base de données](docs/DATABASE_WEB.md) | Tables et migration auth_epoch |
| [Sécurité](docs/SECURITE_WEB.md) | Protections et limites |
| [Design](docs/DESIGN_WEB.md) | Charte et responsive |
| [Tests](docs/TESTS_WEB.md) et [recette](docs/RECETTE_FONCTIONNELLE_WEB.md) | Validation et reproduction |
| [Journal d'intégration](docs/JOURNAL_INTEGRATION_WEB.md) | Historique fichier par fichier |
| [Authentification et MFA](docs/auth-mfa/README.md) | Documentation du lot auth/MFA |
| [Évaluation et RBAC](docs/evaluation-rbac/README.md) | Documentation du lot évaluation/administration |
| [Organisation Git](docs/DEVELOPPEMENT_WEB.md) | Travail en binôme et fusion |
| [Étape 04](docs/INTEGRATION_IA.md) | Préparation de l'intégration IA |
| [Analyse des données](ai/reports/rapport_eda.md) et [entraînement](ai/reports/rapport_entrainement.md) | Rapports IA |

## Règles impératives

Les mots de passe évalués ne sont ni enregistrés, ni journalisés, ni conservés sous forme de hash ou de caractéristiques. Seuls les mots de passe d'authentification sont hachés pour une vérification ultérieure. Le MFA et les permissions restent obligatoires. Aucun réentraînement, aucune utilisation de zxcvbn en inférence web. Ne jamais commiter les secrets, bases locales ou environnements virtuels.
