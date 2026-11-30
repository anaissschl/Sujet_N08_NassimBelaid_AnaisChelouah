# Installation et configuration locale

## Prérequis

Git, Python 3.13.3 (version utilisée lors de l'initialisation), accès au dépôt et PowerShell. Les dépendances web sont séparées de celles de l'entraînement IA. SQLite est fourni par Python. Bootstrap est servi localement depuis les ressources suivies par Git ; aucun Node.js n'est requis pour le socle.

## 1. Récupérer le projet

```powershell
git clone <URL_DU_DEPOT>
cd SecuriteLogicielle-mini-projet
git fetch origin
git switch main
```

Avant fusion du socle, utiliser `feat/web-foundation` plutôt que `main` ; après création des branches individuelles, utiliser la branche attribuée. Ne pas recloner un dépôt déjà présent.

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

```powershell
cd web
python -m flask --app run init-db
python -m pytest tests -q
python run.py
```

Base locale : `web/instance/app.sqlite3`. Adresse : http://127.0.0.1:5000. Arrêt : Ctrl+C. Le serveur intégré ne doit pas être exposé publiquement.

## 5. Diagnostic

| Symptôme | Action |
|---|---|
| Module introuvable | Vérifier l'interpréteur et réinstaller les dépendances web |
| SECRET_KEY is missing | Vérifier que `web/.env` contient une clé locale |
| MFA_ENCRYPTION_KEY is missing / invalid | Vérifier la variable et son format Fernet, sans afficher la clé |
| no such table: users | Exécuter init-db depuis web/ |
| Missing user_loader | Vérifier la présence du chargeur réel dans extensions.py |
| Port 5000 occupé | `python -m flask --app run run --port 5001` |
| CSS absent | Vérifier les ressources locales et les réponses HTTP dans le navigateur |

Retour à la racine : `cd ..`. Ne pas commiter `.env`, `.venv` ni la base SQLite. Les paramètres de production (HTTPS, stockage partagé de rate limiting, déploiement WSGI) ne sont pas encore définis.
