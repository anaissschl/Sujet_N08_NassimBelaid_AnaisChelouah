# Base de données SQLite

## Périmètre

`web/instance/app.sqlite3` est la base locale, créée par `python -m flask --app run init-db` depuis `web/`. `SQLALCHEMY_DATABASE_URI = "sqlite:///app.sqlite3"` est résolue dans le dossier instance Flask. Chaque membre possède une base indépendante ; les tests utilisent SQLite en mémoire ou une base fichier temporaire pour la concurrence.

## Modèle User

Fichiers : `app/models/user.py`, `roles.py`, `__init__.py`. La table `users` stocke les comptes. La table `auth_sessions` stocke les sessions serveur (voir [Cycle de vie des sessions](auth-mfa/SESSIONS_LIFECYCLE_WEB.md)).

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
| auth_epoch | Integer | Non nul, entier positif ou nul, défaut 0 ; version du statut |
| created_at | DateTime | Non nul ; date UTC sans tzinfo, défaut Python |

Contraintes `ck_users_role` : rôle limité à USER/ADMIN ; `ck_users_mfa_secret` : un MFA activé exige un secret non nul. `UserMixin` permet l'utilisation avec Flask-Login ; `is_admin` renvoie si le rôle est ADMIN.

SQLite ne garantit pas à lui seul les longueurs de VARCHAR ni la validité d'un email ou d'un hash. Les services de création de compte valident et normalisent les entrées, traitent les doublons avec IntegrityError et rollback, et imposent les règles métier. La vérification d'un secret Fernet valide et la protection contre la réutilisation TOTP ne sont pas assurées par les seules contraintes SQL.

## Chargement d'un utilisateur

`app/extensions.py::load_user(user_id)` convertit l'identifiant en entier positif représentable dans SQLite, récupère le compte via `db.session.get(User, user_id)` et retourne None pour un identifiant invalide, un compte inexistant ou désactivé.

Le chargeur exige aussi une session serveur authentifiée, non expirée, non révoquée, associée à un compte actif dont le MFA est activé. `login_user()` intervient seulement après les deux facteurs.

## Données autorisées et interdites

Le hash d'un mot de passe de compte est autorisé ; le mot de passe en clair ne l'est pas. Le secret TOTP doit être chiffré avant stockage. Les mots de passe soumis à l'évaluation, leurs hash, leurs caractéristiques et les historiques d'évaluation ne sont pas persistés dans ce projet.

## Initialisation et évolution

```powershell
cd web
.\.venv\Scripts\python.exe -m flask --app run init-db
.\.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('instance/app.sqlite3'); print(c.execute('PRAGMA table_info(users)').fetchall()); c.close()"
```

`db.create_all()` crée les tables absentes, mais ne réalise pas de migration. Depuis la phase 3.3.4, `init-db` appelle en plus `security/session_schema.py::upgrade_auth_epoch()` : si la colonne manque, elle est ajoutée avec la valeur 0 et une contrainte d'intégrité. Les sessions antérieures non révoquées sont invalidées dans la même transaction, sans supprimer les comptes, les hashes ou les secrets MFA. Un nouvel appel ne révoque pas les sessions créées après la migration.

Avant de migrer une ancienne base, arrêter toutes les instances du serveur et sauvegarder la base SQLite avec son API de sauvegarde (conserver la copie hors de Git). Exécuter `init-db` avant le premier démarrage avec le schéma actuel. Ne jamais supprimer la base pour migrer. Cette migration ciblée est prévue pour SQLite, pas un système général de migrations. Une base non migrée ne doit pas être utilisée avec le nouveau code. `init-db` ne crée pas d'administrateur réel.

Le service administratif incrémente `auth_epoch` à chaque changement effectif de statut. Le premier facteur conserve temporairement la version lue et le hash vérifié ; un UPDATE conditionnel les compare à la ligne courante, avant insertion de la session PENDING dans la même transaction. Une désactivation/réactivation invalide ainsi un premier facteur en cours même si le compte est redevenu actif. Les changements de statut doivent passer par le service administratif, et non par une modification SQL manuelle.


## Schéma intégré de la table auth_sessions

| Colonne | Rôle |
|---|---|
| `id` | Clé primaire Integer |
| `user_id` | FK non nulle vers `users.id`, index, ON DELETE CASCADE |
| `token_hash` | Empreinte SHA-256 unique, 64 caractères hexadécimaux minuscules |
| `state` | PENDING ou AUTHENTICATED |
| `created_at` | Date de création UTC |
| `expires_at` | Date d'expiration strictement postérieure à la création |
| `revoked_at` | Nullable ; sinon supérieure ou égale à la création |

Les clés étrangères SQLite sont activées lors de l'initialisation. Les tables et contraintes sont définies dans `web/app/models/`. Aucune table d'historique d'évaluation. Les migrations de schéma futures nécessiteront une procédure explicite ; `init-db` ne remplace pas un outil général de migrations.
