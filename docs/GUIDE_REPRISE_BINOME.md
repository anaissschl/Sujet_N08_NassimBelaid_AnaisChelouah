# SécuLog — Guide de reprise en binôme

**Étape 03 : terminée sur le plan fonctionnel et graphique.** Référence : 504 tests automatisés réussis, aucun échec. L'évaluation reste simulée jusqu'à l'intégration du Random Forest (étape 04).

Ce guide permet de récupérer la version intégrée, de mettre à jour son environnement local, de conserver ses propres comptes et de créer son propre administrateur. Les commandes sont prévues pour Windows PowerShell. Exécuter les sections dans l'ordre et s'arrêter en cas d'erreur.

## 1. Récupérer la branche d'intégration

Si le dépôt est déjà cloné, inutile de le recloner. Arrêter d'abord le serveur Flask (`Ctrl+C`), puis ouvrir PowerShell dans le dépôt.

```powershell
cd (git rev-parse --show-toplevel)
git status
git fetch origin
git branch -r
```

Vérifier que l'arbre de travail est propre avant de changer de branche. En présence de modifications locales ou d'une divergence, ne pas utiliser de reset forcé : conserver le travail et résoudre la situation avec le binôme.

La branche prévue pour les corrections d'intégration est `feat/web-integration`. Vérifier son nom exact dans la liste distante. Si elle s'appelle réellement `web/integration`, remplacer la valeur de `$branch` ci-dessous par `web/integration`.

```powershell
$branch = 'feat/web-integration'

# Vérifier que la branche existe sur GitHub.
git branch -r --list "origin/$branch"
```

Si la référence distante apparaît, utiliser **une seule** des deux commandes suivantes :

```powershell
# Si la branche existe déjà en local :
git switch $branch

# Sinon, pour la première récupération :
# git switch -c $branch --track "origin/$branch"
```

Pour la première récupération, exécuter la seconde commande sans le `#` à la place de la première. Après un changement de branche réussi :

```powershell
git pull --ff-only origin $branch
git status
git branch --show-current
git log --oneline -5
```

Ne pas travailler sur l'ancien lot `feat/evaluation-rbac` ni réappliquer les correctifs ZIP : la branche intégrée contient déjà les modifications communes, à condition que les commits aient été poussés.

Si le dépôt n'est pas encore cloné, récupérer son URL depuis GitHub, exécuter `git clone` avec cette URL, entrer dans le dossier cloné et reprendre les commandes ci-dessus.

## 2. Mettre à jour l'environnement Python

Depuis la racine du dépôt. Réutiliser `web/.venv` s'il existe ; ne pas installer les dépendances web dans l'environnement IA.

```powershell
python --version
if (-not (Test-Path web/.venv/Scripts/python.exe)) {
    python -m venv web/.venv
}
.\web\.venv\Scripts\python.exe --version
.\web\.venv\Scripts\python.exe -m pip install -r web/requirements.txt
.\web\.venv\Scripts\python.exe -m pip check
```

Python 3.13.3 est la référence utilisée côté web lors de l'intégration ; le lot évaluation avait été validé avec Python 3.14.0. Garder l'environnement existant s'il satisfait les dépendances et les tests. Le résultat attendu de `pip check` est `No broken requirements found.`

Toutes les commandes suivantes utilisent directement l'interpréteur du venv, donc son activation manuelle n'est pas nécessaire.

## 3. Configurer ses propres secrets locaux

Le fichier `web/.env` est ignoré par Git. Il n'est pas fourni avec la branche et chaque membre doit posséder ses propres clés. **Si le fichier existe déjà, le conserver**, notamment pour continuer à déchiffrer les secrets MFA des comptes existants.

Depuis la racine, uniquement si le fichier est absent et qu'aucune ancienne base avec des secrets MFA à récupérer ne dépend de clés perdues :

```powershell
if (-not (Test-Path web/.env)) {
    $secret = .\web\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
    $mfaKey = .\web\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    @"
SECRET_KEY=$secret
MFA_ENCRYPTION_KEY=$mfaKey
SESSION_COOKIE_SECURE=0
RATELIMIT_STORAGE_URI=memory://
SECULOG_ENV=development
EVALUATION_MOCK_ENABLED=false
EVALUATION_MOCK_SCENARIO=medium
"@ | Set-Content -Encoding ascii web/.env
    Remove-Variable secret, mfaKey
}
```

Ne pas copier le `.env` de l'autre membre, ne pas afficher les clés et ne pas les commiter. Si une ancienne base existe mais que ses clés sont perdues, s'arrêter : de nouvelles clés Fernet ne permettront pas de lire les anciens secrets MFA.

## 4. Initialiser ou migrer sa base locale

La base SQLite se trouve dans `web/instance/app.sqlite3`. Chaque membre possède sa propre base, non partagée par Git. L'intégration a ajouté la table `auth_sessions` et la colonne `users.auth_epoch`.

Depuis la racine, sauvegarder une base existante (serveur et autres processus utilisant la base arrêtés) :

```powershell
if (Test-Path web/instance/app.sqlite3) {
    $backup = Join-Path $HOME ("seculog-backup-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.sqlite3')
    .\web\.venv\Scripts\python.exe -c "import sqlite3, sys; src=sqlite3.connect('web/instance/app.sqlite3'); dst=sqlite3.connect(sys.argv[1]); src.backup(dst); dst.close(); src.close()" $backup
    if ($LASTEXITCODE -ne 0) { throw 'La sauvegarde a échoué. Ne pas lancer init-db.' }
    Write-Host "Sauvegarde créée : $backup"
}
```

Puis :

```powershell
cd web
.\.venv\Scripts\python.exe -m flask --app run init-db
```

Résultat attendu : `Database initialized successfully.` Si la colonne `auth_epoch` manque, la migration affiche aussi `Schema auth_epoch upgraded; existing sessions revoked.` Elle conserve les comptes, hashes, rôles et secrets MFA existants, mais révoque les anciennes sessions une seule fois. Il faudra alors se reconnecter. Ne pas supprimer la base pour résoudre une erreur de migration.

## 5. Créer son propre compte ADMIN

Depuis `web/`, serveur arrêté, dans un terminal PowerShell interactif :

```powershell
.\.venv\Scripts\python.exe -m flask --app run create-admin
```

La commande demande :

| Champ | Exemple ou règle |
| --- | --- |
| Nom d'utilisateur | `admin_binome` (3 à 80 caractères : lettres ASCII, chiffres, `_`, `-`, `.`) |
| Adresse email | `admin_binome@example.com` (adresse de test valide et inédite) |
| Mot de passe | À choisir soi-même, de 12 à 128 caractères, pas uniquement des espaces |
| Confirmation | Ressaisir le même mot de passe |

La saisie du mot de passe est masquée. Ne pas passer de mot de passe dans les arguments PowerShell. Résultat attendu :

```text
Compte ADMIN créé. Configurez le MFA lors de sa première connexion.
```

La commande crée un nouveau compte actif avec le rôle `ADMIN`, hache son mot de passe avec Argon2id et n'ouvre aucune session. Elle refuse les doublons sans modifier ni promouvoir les comptes existants. Si le compte ADMIN existe déjà et fonctionne, ne pas le recréer. Aucun compte administrateur commun ni mot de passe par défaut n'est nécessaire. Il n'est plus nécessaire de manipuler SQLite ou d'utiliser le shell Flask pour attribuer le rôle ADMIN.

## 6. Lancer l'application en HTTP local

Toujours depuis `web/` :

```powershell
.\.venv\Scripts\python.exe run_local.py --scenario medium
```

Ouvrir <http://127.0.0.1:5001>. Aucun certificat TLS n'est nécessaire. HTTPS reste prévu pour un déploiement futur, pas pour le développement local. Le CSRF, le MFA, le RBAC et la révocation des sessions restent actifs.

Si le port est occupé, arrêter l'autre serveur ou utiliser :

```powershell
.\.venv\Scripts\python.exe run_local.py --port 5002 --scenario medium
```

Dans ce cas, ouvrir <http://127.0.0.1:5002>. Utiliser seulement des données fictives et ne pas exposer le serveur HTTP sur le réseau.

### Se connecter en tant qu'ADMIN

1. Ouvrir <http://127.0.0.1:5001/auth/login> (adapter le port si nécessaire).
2. Saisir l'email et le mot de passe choisis lors de `create-admin`.
3. À la première connexion, scanner le QR code avec une application d'authentification TOTP, ou saisir sa clé manuellement.
4. Saisir le code à six chiffres. Ne jamais partager le QR code ni la clé MFA.
5. Le lien **Administration** apparaît après validation du MFA. La page est accessible à `/admin/`.

Lors des connexions suivantes, utiliser le code TOTP courant. Si un code a déjà été utilisé, attendre le suivant.

### Créer et utiliser un compte USER

Dans une autre session de navigateur, s'inscrire via `/auth/register` avec des identifiants différents de ceux de l'ADMIN. L'inscription publique impose le rôle USER. Se connecter, configurer son propre MFA et valider le code TOTP. Le USER accède au profil et à l'évaluation, mais pas à l'administration (HTTP 403).

### Tester l'évaluation simulée

Arrêter le serveur (`Ctrl+C`) avant de changer de scénario :

| Commande depuis `web/` (avec `.venv\Scripts\python.exe`) | Résultat |
| --- | --- |
| `run_local.py --scenario weak` | Faible |
| `run_local.py --scenario medium` | Moyen |
| `run_local.py --scenario strong` | Fort |
| `run_local.py` | Service d'évaluation indisponible |

Le résultat dépend du scénario configuré, pas du mot de passe saisi. Le véritable Random Forest sera raccordé à l'étape 04.

## 7. Vérifier le fonctionnement et les tests

Arrêter le serveur ou ouvrir un second terminal dans `web/`. Exécuter :

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m pip check
```

Référence attendue : `504 passed`, zéro échec. Les tests utilisent des configurations et bases de test isolées, pas les comptes locaux. Si le résultat diffère, conserver les messages d'erreur et les transmettre au binôme sans modifier les assertions au hasard.

Vérifications manuelles essentielles :

- [ ] Créer son propre ADMIN avec la CLI et valider son MFA.
- [ ] Inscrire un USER et valider son MFA ; vérifier le profil et l'évaluation.
- [ ] Vérifier qu'un USER ne peut pas accéder à `/admin/`.
- [ ] Connecter le même USER dans deux profils de navigateur distincts (pas seulement deux onglets).
- [ ] Depuis l'ADMIN, désactiver ce USER : les deux sessions doivent être refusées à la requête suivante.
- [ ] Réactiver le USER : les anciennes sessions restent inutilisables ; une nouvelle connexion avec MFA fonctionne.
- [ ] Tester la déconnexion et les trois scénarios d'évaluation avec des mots de passe fictifs.
- [ ] Vérifier les interfaces en desktop et mobile.

La recette détaillée est disponible dans [RECETTE_FONCTIONNELLE_WEB.md](RECETTE_FONCTIONNELLE_WEB.md).

## 8. Transmettre la validation au binôme

Depuis `web/`, revenir à la racine et vérifier l'état du dépôt :

```powershell
cd (git rev-parse --show-toplevel)
git status
git branch --show-current
git rev-parse --short HEAD
git check-ignore web/.env web/.venv/ web/instance/app.sqlite3
```

Communiquer la branche, le SHA, le résultat des tests et les éventuelles anomalies. Ne jamais partager `.env`, `.venv`, base SQLite, mots de passe, cookies, jetons CSRF ou secrets MFA. Les opérations locales d'installation, de création ADMIN et de migration ne nécessitent aucun commit.

## 9. Documents à lire avant l'étape 04

- [BILAN_ETAPE_03.md](BILAN_ETAPE_03.md) : état final de l'application.
- [JOURNAL_INTEGRATION_WEB.md](JOURNAL_INTEGRATION_WEB.md) : modifications par phase, fichier et commit prévu, avec leurs raisons.
- [CONTRATS_WEB.md](CONTRATS_WEB.md) et [SECURITE_WEB.md](SECURITE_WEB.md) : règles communes à préserver.
- [INSTALLATION_WEB.md](INSTALLATION_WEB.md) et [DATABASE_WEB.md](DATABASE_WEB.md) : installation, diagnostic et migration.
- [INTEGRATION_IA.md](INTEGRATION_IA.md) : préparation de l'intégration du Random Forest existant, sans réentraînement ni zxcvbn en production.

Ne commencer l'étape 04 qu'après avoir synchronisé la branche de référence avec le binôme et confirmé la stabilité de l'étape 03.