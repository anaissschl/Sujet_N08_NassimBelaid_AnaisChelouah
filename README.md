# SécuLog

## Présentation

Mini-projet de sécurité logicielle portant sur la conception
et le développement d'une application web sécurisée pour
l'évaluation de la robustesse des mots de passe par
intelligence artificielle.

## Objectifs

- Authentification sécurisée des utilisateurs.
- Authentification multifacteur (MFA).
- Contrôle d'accès basé sur les rôles (RBAC).
- Évaluation de la robustesse par intelligence artificielle.
- Génération de recommandations personnalisées.
- Confidentialité des mots de passe évalués.

## Technologies

- Python
- Flask
- SQLite / SQLAlchemy
- HTML, CSS, JavaScript et Bootstrap
- Argon2id
- Fernet
- PyOTP
- Scikit-learn
- Random Forest
- Pytest

## Avancement

- [x] Étape 01 : Préparation et analyse des données.
- [x] Étape 02 : Développement et évaluation du modèle IA.
- [ ] Étape 03 : Développement de l'application web.
  - [x] Initialisation de l'architecture commune.
  - [ ] Authentification, MFA et sessions.
  - [ ] Évaluation, RBAC et administration.
  - [ ] Validation fonctionnelle et sécuritaire.
- [ ] Étape 04 : Intégration du modèle IA.

## Documentation

### Intelligence artificielle

- [Rapport d'analyse des données](ai/reports/rapport_eda.md)
- [Rapport d'entraînement](ai/reports/rapport_entrainement.md)

### Application web

- [Guide de démarrage](web/README.md)
- [Installation](docs/INSTALLATION_WEB.md)
- [Architecture](docs/ARCHITECTURE_WEB.md)
- [Base de données](docs/DATABASE_WEB.md)
- [Sécurité](docs/SECURITE_WEB.md)
- [Charte graphique](docs/DESIGN_WEB.md)
- [Contrats techniques](docs/CONTRATS_WEB.md)
- [Tests](docs/TESTS_WEB.md)
- [Guide de développement](docs/DEVELOPPEMENT_WEB.md)
- [Intégration IA](docs/INTEGRATION_IA.md)

## Confidentialité

Les mots de passe soumis à l'évaluation ne doivent jamais
être enregistrés, journalisés ou conservés.

L'application utilisera exclusivement le modèle Random
Forest déjà entraîné, sans réentraînement ni utilisation
de zxcvbn lors de l'inférence.