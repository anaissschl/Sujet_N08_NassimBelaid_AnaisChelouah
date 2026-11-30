# Base de données SQLite

## Périmètre

`web/instance/app.sqlite3` est la base locale, créée par `python -m flask --app run init-db` depuis `web/`. `SQLALCHEMY_DATABASE_URI = "sqlite:///app.sqlite3"` est résolue dans le dossier instance Flask. Chaque membre possède une base indépendante ; les tests utilisent SQLite en mémoire.

## Modèle User

Fichiers : `app/models/user.py`, `roles.py`, `__init__.py`. La table `users` constitue la seule table prévue dans le socle.

| Colonne | Type SQLAlchemy | Contraintes / défaut |
|---|---|---|
| id | Integer | Clé primaire |
| username | String(80) | Non nul, unique |
| email | String(255) | Non nul, unique |
| password_hash | String(255) | Non nul ; empreinte Argon2id attendue |
| role | String(20) | Non nul, USER par défaut ; USER ou ADMIN |
| mfa_secret_encrypted | Text | Nullable ; secret Fernet |
| mfa_enabled | Boolean | Non nul, faux par défaut |
| mfa_last_used_step | Integer | Nullable ; dernier pas TOTP accepté |
| is_active | Boolean | Non nul, vrai par défaut |
| created_at | DateTime | Non nul ; date UTC sans tzinfo, défaut Python |

Contraintes `ck_users_role` : rôle limité à USER/ADMIN ; `ck_users_mfa_secret` : un MFA activé exige un secret non nul. `UserMixin` permet l'utilisation avec Flask-Login ; `is_admin` renvoie si le rôle est ADMIN.

SQLite ne garantit pas à lui seul les longueurs de VARCHAR ni la validité d'un email ou d'un hash. Les services devront valider et normaliser les entrées, traiter les doublons avec IntegrityError et rollback, et imposer les règles métier. La vérification d'un secret Fernet valide et la protection contre la réutilisation TOTP ne sont pas assurées par les seules contraintes SQL.

## Chargement d'un utilisateur

`app/extensions.py::load_user(user_id)` convertit l'identifiant en entier positif représentable dans SQLite, récupère le compte via `db.session.get(User, user_id)` et retourne None pour un identifiant invalide, un compte inexistant ou désactivé.

Ce chargeur ne vérifie pas la réussite du MFA. Le module auth/mfa doit garantir que `login_user()` est appelé uniquement après les deux facteurs.

## Données autorisées et interdites

Le hash d'un mot de passe de compte est autorisé ; le mot de passe en clair ne l'est pas. Le secret TOTP doit être chiffré avant stockage. Les mots de passe soumis à l'évaluation, leurs hash, leurs caractéristiques et les historiques d'évaluation ne sont pas persistés dans ce projet.

## Initialisation et évolution

```powershell
cd web
python -m flask --app run init-db
python -c "import sqlite3; c=sqlite3.connect('instance/app.sqlite3'); print(c.execute('PRAGMA table_info(users)').fetchall()); c.close()"
```

`db.create_all()` crée les tables absentes, mais ne réalise pas de migration. Toute évolution du schéma doit être coordonnée ; une migration pourra être introduite si nécessaire. Ne pas supprimer une base contenant de vrais comptes pour appliquer une modification de schéma. Aucune création d'administrateur réel n'est actuellement fournie par la commande init-db ; prévoir une commande locale contrôlée pendant le développement individuel.
