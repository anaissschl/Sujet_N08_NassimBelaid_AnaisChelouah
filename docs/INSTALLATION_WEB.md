# Installation et configuration locale

## Prérequis

Git, Python 3.13.3 (version utilisée lors de l'initialisation), accès au dépôt et PowerShell. Les dépendances web sont séparées de celles de l'entraînement IA. SQLite est fourni par Python. Bootstrap est servi localement depuis les ressources suivies par Git ; aucun Node.js n'est requis pour le socle.

## 1. Récupérer le projet

```powershell
git clone <URL_DU_DEPOT>
cd SecuriteLogicielle-mini-projet
git fetch origin
git branch -avv
```

Sélectionner la branche de clôture de l’étape 03 confirmée par le binôme (voir [Guide de reprise](GUIDE_REPRISE_BINOME.md)), puis `git pull --ff-only`. Ne pas recloner un dépôt déjà présent.

## 2. Installer l'environnement web

Depuis la racine, si nécessaire désactiver l'ancien environnement (`deactivate`).

```powershell
python --version
python -m venv web/.venv
.\web\.venv\Scripts\Activate.ps1
python -m pip install -r web/requirements.txt
python -m pip check
python -c "import sys; print(sys.executable)"
```

Le chemin Python doit finir par `web\.venv\Scripts\python.exe`. Si l'activation PowerShell est bloquée, on peut utiliser directement `web\.venv\Scripts\python.exe` depuis la racine, ou `.venv\Scripts\python.exe` depuis `web/`.

Les versions réellement installées sont consignées dans `web/requirements.txt`, généré avec pip freeze. Les dépendances directes prévues sont Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, argon2-cffi, PyOTP, qrcode[pil], cryptography, Flask-Limiter, python-dotenv et pytest.

## 3. Générer les secrets locaux

Ne jamais copier le fichier `.env` d'un autre membre. `web/.env.example` décrit les variables attendues. Ce bloc crée uniquement un fichier absent :

```powershell
if (-not (Test-Path web/.env)) {
    $secret = python -c "import secrets; print(secrets.token_hex(32))"
    $mfaKey = python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    @"
SECRET_KEY=$secret
MFA_ENCRYPTION_KEY=$mfaKey
SESSION_COOKIE_SECURE=0
RATELIMIT_STORAGE_URI=memory://
"@ | Set-Content -Encoding ascii web/.env
}
git check-ignore web/.env
```

| Variable | Rôle |
|---|---|
| `SECRET_KEY` | Signature des sessions et jetons CSRF |
| `MFA_ENCRYPTION_KEY` | Clé Fernet distincte, requise pour les secrets TOTP |
| `SESSION_COOKIE_SECURE` | `0` seulement pour HTTP local ; `1` en HTTPS |
| `RATELIMIT_STORAGE_URI` | `memory://` en développement monoprocessus |

Si `.env` existe, vérifier les variables sans afficher leurs valeurs dans un terminal partagé. Ne pas régénérer une clé MFA si des secrets sont déjà chiffrés. La perte de cette clé nécessite une procédure de récupération/réenrôlement. Une modification de SECRET_KEY invalide les anciennes signatures de session.

## 4. Initialiser et démarrer

Si une base existe, arrêter le serveur et faire une sauvegarde SQLite avant `init-db`. La migration 3.3.4 ajoute `auth_epoch` si nécessaire et révoque les sessions héritées une seule fois ; elle conserve les comptes. Voir [Base de données](DATABASE_WEB.md).

```powershell
cd web
python -m flask --app run init-db
python -m pytest tests -q
python run_local.py --scenario medium
```

Référence finale de la suite : 504 tests réussis, selon la validation locale du 4 décembre 2026. Base locale : `web/instance/app.sqlite3`. Adresse : http://127.0.0.1:5001. Arrêt : Ctrl+C. Le serveur intégré ne doit pas être exposé publiquement.

## 5. Diagnostic

| Symptôme | Action |
|---|---|
| Module introuvable | Vérifier l'interpréteur et réinstaller les dépendances web |
| SECRET_KEY is missing | Vérifier que `web/.env` contient une clé locale |
| MFA_ENCRYPTION_KEY is missing / invalid | Vérifier la variable et son format Fernet, sans afficher la clé |
| no such table: users / no such column: users.auth_epoch | Sauvegarder la base existante puis exécuter init-db depuis web/ |
| Missing user_loader | Vérifier la présence du chargeur réel dans extensions.py |
| Port 5001 occupé | `python run_local.py --port 5002 --scenario medium` |
| CSS absent | Vérifier les ressources locales et les réponses HTTP dans le navigateur |

Retour à la racine : `cd ..`. Ne pas commiter `.env`, `.venv` ni la base SQLite. Les paramètres de production (HTTPS, stockage partagé de rate limiting, déploiement WSGI) ne sont pas encore définis.

## 6. Deux modes distincts (phase 3.3.5)

**Local, mode recommandé :** `python run_local.py --scenario medium` depuis `web/` (ou `.\.venv\Scripts\python.exe run_local.py --scenario medium` avec l'interpréteur explicite). Le lanceur fixe HTTP, 127.0.0.1, port 5001, cookie de session non Secure, profil development et stockage des quotas en mémoire pour ce processus uniquement. Aucun certificat, aucun débogueur interactif. Sans `--scenario`, le simulateur est désactivé. `--scenario weak|medium|strong` l'active explicitement. Les secrets et la base existants sont conservés. Utiliser des comptes et mots de passe fictifs ; ne pas exposer le serveur sur le LAN. Si le navigateur force HTTPS suite à un essai antérieur, utiliser une nouvelle fenêtre privée ou un nouveau port et vérifier ses réglages HTTPS uniquement pour ce site local.

**Déploiement futur :** ne pas utiliser `run_local.py` ni le serveur intégré. Prévoir un serveur WSGI et un frontal TLS avec certificat valide et redirection HTTP vers HTTPS au frontal ; configurer `SESSION_COOKIE_SECURE=1`, `SECULOG_ENV=production`, `EVALUATION_MOCK_ENABLED=false` et un stockage des quotas partagé si plusieurs processus. Faire reconnaître le schéma HTTPS à Flask uniquement via une configuration de proxy de confiance appropriée, sans accepter arbitrairement les en-têtes transférés des clients. Le point d'entrée WSGI reste `run:app` depuis `web/`. Aucun déploiement ou proxy n'est configuré par ce correctif. CSRF actif dans les deux modes, référent strict en HTTPS ; `no-referrer` en HTTP et `same-origin` en HTTPS, HSTS seulement en HTTPS.

Les tests Flask exercent les deux schémas sans certificat ni serveur TLS. Avant publication, une recette réelle navigateur/HTTPS est obligatoire.


## 7. Créer un administrateur (phase 3.3.6)

Depuis `web/`, dans un terminal interactif autorisé, de préférence serveur local arrêté :

```powershell
.\.venv\Scripts\python.exe -m flask --app run init-db
.\.venv\Scripts\python.exe -m flask --app run create-admin
```

Saisir un nom inédit (3 à 80 caractères ASCII parmi lettres, chiffres, `_`, `-`, `.`), une adresse email inédite et un mot de passe de 12 à 128 caractères, non composé uniquement d'espaces, puis sa confirmation. Les identifiants sont normalisés, les espaces du mot de passe sont conservés. La saisie du mot de passe est masquée ; ne jamais l'ajouter aux arguments de commande, à `.env`, aux scripts ou à Git. Si la saisie masquée est indisponible, utiliser un vrai terminal PowerShell. En cas de doublon, la commande refuse sans modifier le compte existant ; il n'est pas nécessaire de recréer un ADMIN déjà fonctionnel.

```powershell
.\.venv\Scripts\python.exe run_local.py --scenario medium
```

Ouvrir http://127.0.0.1:5001/auth/login, saisir les identifiants puis configurer le MFA avec l'application d'authentification. Le lien Administration n'apparaît qu'après validation TOTP. Aucun mot de passe, compte ou secret MFA par défaut. La commande suppose que l'opérateur dispose d'un accès légitime au terminal et à la base ; elle ne doit pas être exposée via une route web. Elle utilise la même base que `run.py`, sans migration supplémentaire après 3.3.4.
