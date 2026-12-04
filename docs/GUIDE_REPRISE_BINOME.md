# SécuLog — Guide de reprise du socle web

**Étape 03 — Phase commune (3.0.1 à 3.0.11)**  
**Branche de référence :** `feat/web-foundation`  
**Environnement :** Windows / PowerShell / Python 3.13.3

## 1. Objectif

Ce guide permet de récupérer le travail commun publié sur GitHub, de préparer son propre environnement local et de reproduire les vérifications de la phase d'initialisation avant de commencer les développements individuels.

Les fichiers sources Flask, les Blueprints, le modèle utilisateur, les mécanismes de sécurité, les templates, Bootstrap, les tests et la documentation sont déjà prévus dans le dépôt. Il n'est donc pas nécessaire de les recréer manuellement : ils sont récupérés via Git. En revanche, l'environnement virtuel, les clés secrètes et la base SQLite doivent être préparés localement sur chaque ordinateur.

Les étapes 01 et 02 (partie IA) sont terminées. L'étape 03 est en cours : le socle web est préparé, mais les parcours d'authentification, MFA, évaluation et administration ne sont pas encore implémentés dans leur intégralité. L'intégration réelle de l'IA relève de l'étape 04.

## 2. Prérequis

- Git installé et accès au dépôt GitHub partagé.
- Python 3.13.3 recommandé, afin de reproduire l'environnement du socle web.
- PowerShell et un éditeur de code, par exemple VS Code.
- Connexion Internet pour récupérer les commits et installer les dépendances Python.

SQLite est inclus avec Python. Il n'est pas nécessaire d'installer un serveur de base de données, Node.js, npm ou Bootstrap séparément. Les datasets et les dépendances d'entraînement IA ne sont pas nécessaires pour cette phase.

Toutes les commandes sont à lancer dans PowerShell. Lorsqu'un bloc échoue, résoudre l'erreur avant de passer au suivant.

## 3. Récupérer la branche commune

### 3.1. Se placer à la racine du dépôt existant

Ouvrir le dossier `SecuriteLogicielle-mini-projet` dans VS Code ou dans PowerShell. Si le dépôt n'est pas encore cloné, récupérer son URL depuis GitHub puis exécuter (remplacer l'URL fictive) :

```powershell
git clone <URL_DU_DEPOT_GITHUB>
cd SecuriteLogicielle-mini-projet
```

Si le dépôt existe déjà, ne pas le recloner. Depuis sa racine, exécuter :

```powershell
git status
git remote -v
git branch -a
```

Si `git status` signale des modifications locales, les sauvegarder dans un commit ou un stash approprié avant de changer de branche. Ne pas utiliser `git reset --hard` ni supprimer les fichiers locaux pour forcer la récupération.

### 3.2. Récupérer et sélectionner la branche

```powershell
git fetch origin
git branch -a
```

Vérifier que `remotes/origin/feat/web-foundation` apparaît. Le nom complet retenu pendant la phase commune est `feat/web-foundation`, et non `feat/web`.

Si la branche n'existe pas encore localement (première récupération) :

```powershell
git switch --track origin/feat/web-foundation
```

Si elle existe déjà localement, utiliser à la place :

```powershell
git switch feat/web-foundation
```

Dans les deux cas, actualiser la branche sans créer de commit de fusion involontaire :

```powershell
git pull --ff-only origin feat/web-foundation
git status
git branch --show-current
git log --oneline -8
```

Résultat attendu : branche `feat/web-foundation`, à jour avec `origin/feat/web-foundation`, arbre de travail propre. Si la branche distante n'existe pas, vérifier auprès de l'autre membre que le push a bien été effectué. Si le pull signale une divergence, s'arrêter et la résoudre ensemble sans forcer.

### 3.3. Vérifier la présence des fichiers communs

```powershell
Get-ChildItem web -Force
Get-ChildItem web/app
Get-ChildItem web/tests
Get-ChildItem docs
```

Structure attendue (simplifiée) :

```text
SecuriteLogicielle-mini-projet/
├── ai/                          # Étapes 01 et 02, inchangées
├── docs/                        # Documentation commune
├── web/
│   ├── app/
│   │   ├── models/
│   │   ├── modules/
│   │   │   ├── auth/
│   │   │   ├── mfa/
│   │   │   ├── evaluation/
│   │   │   └── admin/
│   │   ├── security/
│   │   ├── static/
│   │   ├── templates/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   └── extensions.py
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_models.py
│   │   ├── test_security.py
│   │   ├── test_templates.py
│   │   ├── test_contracts.py
│   │   └── test_foundation.py
│   ├── .env.example
│   ├── requirements.txt
│   ├── run.py
│   └── README.md
├── .gitignore
└── README.md
```

Les dossiers vides ne sont pas suivis par Git. `.venv`, `.env` et `instance/` seront créés localement dans les étapes suivantes.

## 4. Installer l'environnement Python web

Toujours depuis la racine du dépôt. Si un autre environnement virtuel (par exemple celui utilisé pour l'IA) est actif, le désactiver :

```powershell
if ($env:VIRTUAL_ENV) { deactivate }
python --version
```

Version de référence : `Python 3.13.3`. Si plusieurs versions de Python sont installées, sélectionner Python 3.13 avec le lanceur `py` (par exemple `py -3.13 --version` et `py -3.13 -m venv web/.venv`).

### 4.1. Créer et activer l'environnement

```powershell
if (-not (Test-Path web/.venv/Scripts/python.exe)) {
    python -m venv web/.venv
}
.\web\.venv\Scripts\Activate.ps1
python -c "import sys; print(sys.executable)"
python --version
```

Le chemin affiché doit se terminer par `web\.venv\Scripts\python.exe`. La présence de `(.venv)` seule ne garantit pas que le bon environnement est activé.

Si PowerShell bloque l'activation, il est possible d'utiliser directement `& .\web\.venv\Scripts\python.exe` à la place de `python` depuis la racine (et `& .\.venv\Scripts\python.exe` depuis `web/`). Il n'est pas nécessaire de modifier la politique d'exécution globale de Windows.

### 4.2. Installer les dépendances

```powershell
python -m pip install --upgrade pip
python -m pip install -r web/requirements.txt
python -m pip check
```

Résultat attendu : `No broken requirements found.`

Le fichier `web/requirements.txt` fixe les versions de référence. Il comprend les dépendances directes et transitives du socle, notamment Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, argon2-cffi, PyOTP, qrcode[pil], cryptography, Flask-Limiter, python-dotenv et pytest.

Ne pas refaire `pip freeze > web/requirements.txt`, ne pas installer `ai/requirements.txt` dans cet environnement et ne pas modifier les versions partagées sans concertation.

### 4.3. Vérifier Bootstrap

```powershell
Test-Path web/app/static/vendor/bootstrap/bootstrap.min.css
Test-Path web/app/static/vendor/bootstrap/LICENSE
```

Les deux commandes doivent retourner `True`. Bootstrap est déjà hébergé localement et suivi par Git pour respecter la politique CSP. Aucun téléchargement supplémentaire n'est attendu après le pull.

## 5. Configurer les secrets locaux

Le fichier `web/.env.example` est partagé. Le véritable fichier `web/.env` ne doit jamais être partagé ni commité.

Depuis la racine, vérifier les règles d'exclusion :

```powershell
git check-ignore web/.env
```

Le chemin `web/.env` doit apparaître. Si ce n'est pas le cas, corriger l'exclusion avec le binôme avant de générer des secrets.

### 5.1. Générer les deux clés

Exécuter le bloc suivant une seule fois sur une nouvelle installation. Il préserve un éventuel fichier `.env` existant.

```powershell
if (-not (Test-Path web/.env)) {
    $secret = python -c "import secrets; print(secrets.token_hex(32))"
    if ($LASTEXITCODE -ne 0 -or -not $secret) { throw "Generation de SECRET_KEY impossible" }

    $mfaKey = python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    if ($LASTEXITCODE -ne 0 -or -not $mfaKey) { throw "Generation de MFA_ENCRYPTION_KEY impossible" }

    @"
SECRET_KEY=$secret
MFA_ENCRYPTION_KEY=$mfaKey
SESSION_COOKIE_SECURE=0
RATELIMIT_STORAGE_URI=memory://
"@ | Set-Content -Encoding ascii web/.env

    Remove-Variable secret, mfaKey
} else {
    Write-Host "Le fichier web/.env existe deja : conserver ses cles."
}
```

| Variable | Utilité |
|---|---|
| `SECRET_KEY` | Signature des sessions Flask et protection CSRF |
| `MFA_ENCRYPTION_KEY` | Chiffrement Fernet des secrets TOTP |
| `SESSION_COOKIE_SECURE=0` | Autoriser le cookie en HTTP local uniquement |
| `RATELIMIT_STORAGE_URI=memory://` | Limitation des requêtes en mémoire, pour le développement local |

### 5.2. Vérifier la présence des variables sans afficher les clés

```powershell
python -c "from dotenv import dotenv_values; c=dotenv_values('web/.env'); print({k: bool(c.get(k)) for k in ('SECRET_KEY','MFA_ENCRYPTION_KEY','SESSION_COOKIE_SECURE','RATELIMIT_STORAGE_URI')})"
git check-ignore web/.env
```

Les quatre valeurs affichées doivent être `True` pour la configuration proposée. Le démarrage de Flask vérifiera notamment que la clé Fernet est valide. Si le fichier existant est incomplet, compléter uniquement les variables manquantes sans remplacer les clés déjà utilisées.

Ne pas copier les clés de l'autre membre, ni les afficher dans une capture d'écran. Ne pas régénérer la clé MFA après l'enregistrement de secrets TOTP chiffrés : ceux-ci deviendraient illisibles. La modification de `SECRET_KEY` invalide les anciennes signatures de session. En production HTTPS, `SESSION_COOKIE_SECURE` devra être activé et le stockage de limitation devra être adapté au déploiement.

## 6. Initialiser et vérifier SQLite

À partir de cette étape, se placer dans `web/` :

```powershell
cd web
python -m flask --app run init-db
Get-ChildItem instance
```

Résultat attendu :

```text
Database initialized successfully.
app.sqlite3
```

La base réelle locale est située dans `web/instance/app.sqlite3`. La commande `init-db` crée les tables absentes, mais ne met pas à jour le schéma de tables existantes. Ne pas supprimer une base contenant des données utiles en cas de différence de schéma : demander une procédure de mise à jour adaptée.

### 6.1. Vérifier les tables

```powershell
python -c "import sqlite3; c=sqlite3.connect('file:instance/app.sqlite3?mode=ro', uri=True); print(c.execute('SELECT name FROM sqlite_master WHERE type = ?', ('table',)).fetchall()); c.close()"
```

Résultat attendu : `[('users',)]`.

### 6.2. Vérifier les colonnes

```powershell
python -c "import sqlite3; c=sqlite3.connect('file:instance/app.sqlite3?mode=ro', uri=True); print(c.execute('PRAGMA table_info(users)').fetchall()); c.close()"
```

Les dix attributs attendus sont : `id`, `username`, `email`, `password_hash`, `role`, `mfa_secret_encrypted`, `mfa_enabled`, `mfa_last_used_step`, `is_active`, `created_at`.

La base est propre à chaque membre. Aucun compte réel n'est à importer. Aucun mot de passe soumis à l'évaluation ne doit y être enregistré, même sous forme hachée.

## 7. Vérifier l'architecture Flask

Toujours depuis `web/` :

```powershell
python -c "from app import create_app; app=create_app(); print(list(app.blueprints.keys()))"
python -m flask --app run routes
```

Les quatre Blueprints attendus sont :

```text
['auth', 'mfa', 'evaluation', 'admin']
```

Au stade du socle commun, seules la route d'accueil `/` et la route des fichiers statiques `/static/<path:filename>` sont prévues. Les Blueprints sont enregistrés, mais leurs routes métier seront implémentées pendant les développements individuels.

## 8. Exécuter les tests automatisés

Toujours depuis `web/` et avec le bon environnement virtuel :

```powershell
python -m pytest tests -v
```

| Fichier de test | Cas attendus | Vérifications |
|---|---:|---|
| `test_models.py` | 1 | Modèle User, valeurs par défaut, chargement des comptes actifs |
| `test_security.py` | 9 | Argon2id, Fernet, CSRF, en-têtes HTTP, rate limiting, erreurs |
| `test_templates.py` | 4 | Accueil, Bootstrap local, pages d'erreur et CSP |
| `test_contracts.py` | 4 | Visiteur, USER, ADMIN, compte désactivé |
| `test_foundation.py` | 11 | Factory, extensions, init-db, routes de test, HTTPS, clés et contraintes SQLite |
| **Total** | **29** | Socle commun |

Pour une sortie plus courte :

```powershell
python -m pytest tests -q
```

Résultat attendu : `29 passed` sans avertissement lié à la fonction de configuration. Le dernier résultat communiqué par l'autre membre était `30 passed, 1 warning` : Pytest collectait à tort `test_config()` comme un test. Le correctif consiste à renommer cette fonction et ses deux appels en `build_test_config()` dans `test_foundation.py`. Il doit normalement être récupéré via Git. Si l'avertissement est encore présent, vérifier le dernier commit et signaler le problème ; ne pas masquer l'avertissement.

En cas d'échec, isoler le fichier concerné, par exemple :

```powershell
python -m pytest tests/test_foundation.py -v
python -m pytest tests/test_contracts.py -v
python -m pytest tests/test_security.py -v
```

Les tests du socle utilisent des bases SQLite en mémoire et des données synthétiques. Les fixtures simulent des utilisateurs uniquement dans l'environnement de test. Ne pas désactiver CSRF, MFA ou les protections de session dans l'application normale pour faire passer les tests.

Les 29 tests valident le socle initial, pas l'intégralité de la sécurité de l'application finale.

## 9. Démarrer l'application et effectuer les tests manuels

Depuis `web/` :

```powershell
python run_local.py --port 5000 --scenario medium
```

Résultat attendu :

```text
 * Serving Flask app 'app'
 * Debug mode: off
 * Running on http://127.0.0.1:5000
```

L'avertissement relatif au serveur de développement est normal. Ne pas exposer ce serveur publiquement.

### 9.1. Tester les pages et les ressources

Ouvrir le navigateur et vérifier les adresses suivantes :

| Adresse | Résultat attendu |
|---|---|
| http://127.0.0.1:5000/ | Accueil SécuLog — HTTP 200 |
| http://127.0.0.1:5000/unknown | Page d'erreur graphique — HTTP 404 |
| http://127.0.0.1:5000/static/css/main.css | CSS commun — HTTP 200 |
| http://127.0.0.1:5000/static/vendor/bootstrap/bootstrap.min.css | Bootstrap local — HTTP 200 |
| http://127.0.0.1:5000/static/js/main.js | JavaScript commun — HTTP 200 |
| http://127.0.0.1:5000/__test__/identity | Route de simulation inaccessible — HTTP 404 |

Un éventuel `404` pour `/favicon.ico` n'empêche pas le fonctionnement de l'application.

### 9.2. Vérifier l'interface et la CSP

Dans les outils de développement du navigateur (`F12`), examiner la console et l'onglet Réseau. Vérifier que les feuilles de style et les scripts sont chargés localement, sans erreur CSP liée aux ressources nécessaires. Tester le mode responsive à 375 px, 768 px et 1440 px : navigation, cartes, textes et pied de page doivent rester lisibles, sans défilement horizontal non voulu.

### 9.3. Vérifier les en-têtes HTTP

En laissant le serveur actif, ouvrir un deuxième terminal :

```powershell
curl.exe -I http://127.0.0.1:5000/
```

Vérifier notamment :

```text
HTTP/1.1 200 OK
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer
Permissions-Policy: camera=(), microphone=(), geolocation=()
Content-Security-Policy: default-src 'self'; ...
Cache-Control: no-store
```

L'en-tête HSTS n'est pas attendu en HTTP local : son comportement sous HTTPS est vérifié par les tests automatisés. Le lanceur local ne nécessite aucun certificat ; en HTTPS futur, la politique du référent devient same-origin sans désactiver CSRF strict. Les cookies sécurisés sont également testés avec une configuration HTTPS dédiée.

Arrêter le serveur dans le premier terminal avec `Ctrl + C`.

## 10. Vérifier Git et l'absence de fichiers sensibles

Revenir à la racine du dépôt :

```powershell
cd ..
git check-ignore web/.env web/.venv/ web/instance/app.sqlite3
git ls-files -- web/.env web/.venv/ web/instance/
git ls-files -- web/.env.example
```

- `git check-ignore` doit afficher les trois chemins locaux.
- La deuxième commande ne doit rien afficher : aucun secret, environnement virtuel ni fichier de base locale ne doit être suivi.
- La troisième doit afficher `web/.env.example`.

Vérifier également la préservation de la partie IA par rapport au commit de référence de l'étape 02 (`f24418d`) :

```powershell
git diff f24418d -- ai/
git status
git branch --show-current
```

Le diff IA doit être vide et le dépôt doit être propre. Une installation locale réussie ne doit créer aucun changement suivi par Git. Il n'est donc pas nécessaire de faire un commit ou un push pour valider sa propre installation.

## 11. Dépannage rapide

| Symptôme | Action |
|---|---|
| Branche distante absente | `git fetch origin`, vérifier le nom et demander si le push est effectué |
| `ModuleNotFoundError` | Vérifier `sys.executable`, puis réinstaller `web/requirements.txt` depuis la racine |
| Activation PowerShell bloquée | Utiliser directement l'exécutable Python du venv, comme indiqué au §4.1 |
| `SECRET_KEY is missing` | Vérifier que `web/.env` existe et contient la variable |
| `MFA_ENCRYPTION_KEY is missing` / `Invalid MFA encryption key` | Vérifier la présence et le format Fernet de la clé locale sans la publier |
| `no such table: users` | Relancer `python -m flask --app run init-db` depuis `web/` |
| `Missing user_loader or request_loader` | Vérifier que le dernier commit contient le chargeur réel dans `web/app/extensions.py` |
| `30 passed, 1 warning` | Vérifier la correction du nom de `test_config()` mentionnée au §8 |
| Port 5000 déjà utilisé | Arrêter le serveur précédent ou lancer `python -m flask --app run run --port 5001` depuis `web/` |
| CSS absent ou CSP bloquante | Vérifier les ressources statiques locales, le pull et la console du navigateur |
| Fichier sensible déjà suivi par Git | Ne pas pousser ; prévenir le binôme pour le retirer correctement et renouveler les clés exposées si nécessaire |

Ne pas corriger une erreur en désactivant les mécanismes de sécurité ou en supprimant des données existantes.

## 12. Documents à lire avant de développer

- [Guide de démarrage web](../web/README.md)
- [Contrats techniques entre les modules](CONTRATS_WEB.md) — routes, permissions, sessions et fixtures.
- [Architecture web](ARCHITECTURE_WEB.md)
- [Base de données](DATABASE_WEB.md)
- [Sécurité](SECURITE_WEB.md)
- [Charte graphique](DESIGN_WEB.md)
- [Tests](TESTS_WEB.md)
- [Organisation des développements](DEVELOPPEMENT_WEB.md)
- [Installation web](INSTALLATION_WEB.md)
- [Consignes d'intégration IA](INTEGRATION_IA.md)

Ces liens supposent que ce guide est placé dans `docs/` et que la documentation commune a été publiée.

## 13. Checklist de validation à compléter par le binôme

- [ ] Dépôt récupéré et branche `feat/web-foundation` à jour.
- [ ] Python et environnement virtuel web vérifiés.
- [ ] Dépendances installées, `pip check` réussi.
- [ ] Bootstrap local et licence présents.
- [ ] Fichier `.env` personnel créé, clés protégées.
- [ ] Base SQLite initialisée ; table `users` et dix colonnes vérifiées.
- [ ] Quatre Blueprints enregistrés.
- [ ] Suite Pytest exécutée et 29 tests réussis sans avertissement de collecte.
- [ ] Page d'accueil et page d'erreur accessibles.
- [ ] Ressources CSS et JavaScript locales accessibles.
- [ ] Route de simulation inaccessible hors des tests.
- [ ] En-têtes de sécurité et CSP vérifiés.
- [ ] Affichage mobile, tablette et ordinateur vérifié.
- [ ] Fichiers sensibles ignorés et non suivis par Git.
- [ ] Partie IA inchangée, dépôt propre.
- [ ] Contrats et documentation commune consultés.

### Résultat à communiquer à l'autre membre

Copier les résultats de `git branch --show-current`, `python --version`, `python -m pip check`, `python -m pytest tests -q` et `git status`, puis confirmer que la base SQLite, la page d'accueil et les vérifications manuelles fonctionnent. Ne transmettre ni `.env`, ni clé, ni base de données.

## 14. Suite du travail — Phase 3.0.12

Une fois les deux installations validées, la branche commune sera fusionnée dans `main`, puis les branches individuelles seront créées à partir du même socle stable :

| Branche | Périmètre |
|---|---|
| `feat/auth-mfa` | Inscription, connexion, MFA, profil et sessions |
| `feat/evaluation-rbac` | Évaluation, résultats, recommandations, RBAC et administration |

Attendre que la fusion et la création des branches soient confirmées avant de commencer à modifier le code. Si la branche individuelle a déjà été créée et publiée après la fusion, la récupérer avec `git fetch origin` puis `git switch --track origin/feat/evaluation-rbac` lors de la première récupération (ou `git switch feat/evaluation-rbac` si elle existe localement), puis `git pull --ff-only origin feat/evaluation-rbac`. Ne pas créer une deuxième branche concurrente sans concertation.

Respecter les contrats communs afin de permettre un développement indépendant. Les fixtures existantes permettent de tester les accès USER et ADMIN sans attendre le module d'authentification réel.

### Consigne IA impérative

Aucun entraînement ni intégration réelle de l'IA n'est demandé pendant cette reprise. Les résultats fictifs de l'étape 03 sont réservés au développement et aux tests, sans algorithme de classification de remplacement. Pour l'étape 04, demander et examiner les quatre fichiers `password_strength_rf.joblib`, `model_config.json`, `features.py` et `inference.py` avant toute implémentation. Respecter le pipeline : mot de passe → `features.py` → Random Forest existant → seuil et contrôle de prudence selon la configuration → Faible/Moyen/Fort et recommandations. Ne jamais intégrer zxcvbn dans l'application ni stocker, journaliser ou renvoyer les mots de passe évalués.

---

**Note de validation :** ce guide est établi à partir des commandes, du code et des résultats partagés pendant la phase commune ainsi que de sa documentation. La version web actuelle du dépôt distant n'a pas été inspectée directement ; les sorties indiquées sont les résultats attendus à confirmer localement. Les cases ne sont pas précochées afin que chaque membre puisse vérifier sa propre installation.