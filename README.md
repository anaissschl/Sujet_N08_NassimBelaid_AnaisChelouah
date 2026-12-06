# SécuLog

**Sujet 08 — Conception et développement d'une application web sécurisée pour l'évaluation de la robustesse des mots de passe par intelligence artificielle**

![Statut](https://img.shields.io/badge/Statut-Projet%20fonctionnel-16803c)
![Python](https://img.shields.io/badge/Python-3.13.3-3776AB)
![Flask](https://img.shields.io/badge/Backend-Flask-333333)
![IA](https://img.shields.io/badge/IA-Random%20Forest-2563eb)

## 1. Présentation du projet

SécuLog est une application web développée dans le cadre du module de **Sécurité logicielle**. Elle permet d'évaluer la robustesse d'un mot de passe à l'aide d'un modèle d'intelligence artificielle entraîné au préalable, de le classer en trois niveaux (Faible, Moyen ou Fort) et de proposer des recommandations adaptées aux caractéristiques détectées.

L'application associe cette évaluation à un système d'authentification multifacteur (MFA) et de contrôle d'accès basé sur les rôles (RBAC). Une exigence centrale du projet est la confidentialité : les mots de passe soumis à l'évaluation ne sont ni enregistrés en base de données ni journalisés.

| Informations académiques | Détails |
| --- | --- |
| Université | Université Abderrahmane Mira — Béjaïa |
| Faculté | Sciences exactes |
| Département | Informatique |
| Niveau | 5e année ingénieur — Génie logiciel |
| Module | Sécurité logicielle |
| Sujet | 08 |
| Année universitaire | 2026–2027 |
| Réalisé par | Nassim Belaid et Anais Chelouah |

## 2. Fonctionnalités principales

- Inscription et connexion sécurisées, avec hachage Argon2id des mots de passe d'authentification.
- Authentification à deux facteurs par code TOTP, configuration via QR code et protection contre le rejeu.
- Gestion des sessions, consultation du profil et déconnexion sécurisée.
- Contrôle d'accès par rôles USER et ADMIN.
- Évaluation réelle de la robustesse des mots de passe par Random Forest et recommandations personnalisées selon les caractéristiques détectées.
- Administration des comptes utilisateurs : consultation, recherche, filtrage, activation et désactivation.
- Protection CSRF, limitation des requêtes, validation côté serveur et gestion sécurisée des erreurs.

| Fonctionnalité | USER | ADMIN |
| --- | :---: | :---: |
| Connexion avec MFA, profil et déconnexion | Oui | Oui |
| Évaluation de mots de passe | Oui | Oui |
| Administration des comptes USER | Non | Oui |

Les comptes ADMIN sont créés exclusivement via la commande d'administration prévue à cet effet, et non via le formulaire public d'inscription.

## 3. Démarrage rapide — Windows / PowerShell

Les commandes suivantes permettent de partir d'une installation neuve jusqu'à l'utilisation de l'application. Le modèle entraîné est fourni dans le dépôt : aucun réentraînement, téléchargement de dataset ou lancement de notebook n'est nécessaire pour utiliser SécuLog.

### 3.1. Prérequis

- [Git](https://git-scm.com/downloads) et accès au dépôt GitHub.
- [Python 3.13.3](https://www.python.org/downloads/release/python-3133/), version utilisée pour la validation de l'environnement web. Lors de l'installation Windows, ajouter Python au PATH ou utiliser le lanceur `py`.
- PowerShell, un navigateur web et une application d'authentification compatible TOTP (par exemple Google Authenticator ou Microsoft Authenticator).
- Une connexion Internet pour récupérer le dépôt et installer les dépendances.

SQLite est fourni avec Python et Bootstrap est servi localement. Aucun serveur de base de données, Node.js ou serveur IA séparé n'est nécessaire.

### 3.2. Récupérer le dépôt

Depuis le dossier dans lequel vous souhaitez installer le projet, copier l'URL HTTPS du dépôt GitHub (bouton **Code**) puis exécuter :

```powershell
$url = Read-Host "URL HTTPS du depot GitHub"
git clone $url SecuLog
cd SecuLog
```

Pour un dépôt privé, accepter préalablement l'invitation GitHub et s'authentifier avec le compte autorisé. Utiliser la branche de livraison indiquée par le binôme. Si la version finale se trouve encore sur `feat/ai-integration`, exécuter depuis le dépôt cloné :

```powershell
git switch feat/ai-integration
```

Si le dépôt est déjà présent, il suffit de se placer à sa racine, de sélectionner la branche de livraison et d'exécuter `git pull --ff-only`.

### 3.3. Créer l'environnement virtuel et installer les dépendances

Depuis la racine du projet :

```powershell
py -3.13 --version
py -3.13 -m venv web/.venv
.\web\.venv\Scripts\python.exe -m pip install --upgrade pip
.\web\.venv\Scripts\python.exe -m pip install -r web/requirements.txt
.\web\.venv\Scripts\python.exe -m pip check
```

Si le lanceur `py` n'est pas disponible, utiliser `python` à la place après avoir vérifié qu'il désigne bien Python 3.13.3. En cas d'environnement virtuel déjà existant et compatible, ne pas le recréer.

Le fichier `web/requirements.txt` inclut `requirements-inference.txt` : cette installation couvre Flask et toutes les dépendances nécessaires au modèle, notamment scikit-learn, Joblib, NumPy et Pandas. Il n'est pas nécessaire d'installer `ai/requirements.txt` pour exécuter l'application.

Résultat attendu de `pip check` : `No broken requirements found.`

Les commandes utilisent directement l'interpréteur du `.venv` pour éviter toute confusion avec Python global et ne nécessitent pas l'activation PowerShell de l'environnement.

### 3.4. Configurer les secrets locaux

Depuis la racine, exécuter le bloc complet ci-dessous. Il génère deux clés distinctes et crée `web/.env` uniquement si ce fichier n'existe pas déjà.

```powershell
if (-not (Test-Path web/.env)) {
    $secret = & .\web\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
    $mfaKey = & .\web\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    @"
SECRET_KEY=$secret
MFA_ENCRYPTION_KEY=$mfaKey
SESSION_COOKIE_SECURE=0
RATELIMIT_STORAGE_URI=memory://
SECULOG_ENV=development
"@ | Set-Content -Encoding ascii web/.env
}
git check-ignore web/.env
```

`SECRET_KEY` protège notamment les signatures de session et les jetons CSRF ; `MFA_ENCRYPTION_KEY` sert à chiffrer les secrets TOTP. Les autres paramètres concernent uniquement le développement local. Si `.env` existe, vérifier sa configuration sans afficher ni remplacer ses clés. La modification d'une clé MFA existante peut rendre les secrets déjà chiffrés inutilisables.

Ne jamais publier le fichier `.env`. Aucun secret partagé ni compte prédéfini n'est nécessaire.

### 3.5. Initialiser la base de données

```powershell
cd web
.\.venv\Scripts\python.exe -m flask --app run init-db
```

La base SQLite locale est créée dans `web/instance/app.sqlite3`. Pour une base existante, arrêter le serveur et effectuer une sauvegarde avant toute initialisation ou migration.

### 3.6. Créer un compte administrateur (facultatif)

Toujours depuis `web/` :

```powershell
.\.venv\Scripts\python.exe -m flask --app run create-admin
```

Renseigner dans le terminal un nom d'utilisateur et une adresse email inédits, puis un mot de passe d'authentification de 12 à 128 caractères et sa confirmation. La saisie du mot de passe est masquée. Le compte ADMIN devra également configurer le MFA lors de sa première connexion.

Cette étape est facultative pour une simple évaluation de mots de passe : un compte USER peut être créé directement depuis l'interface d'inscription. Aucun identifiant ADMIN par défaut n'est fourni.

### 3.7. Lancer l'application

Depuis `web/` :

```powershell
.\.venv\Scripts\python.exe run_local.py
```

Ouvrir **[http://127.0.0.1:5001](http://127.0.0.1:5001)** dans le navigateur.

Le service d'évaluation utilise directement le modèle IA entraîné, sans scénario simulé. Laisser le terminal ouvert durant l'utilisation et arrêter le serveur avec `Ctrl+C`.

En cas de port occupé, utiliser `python run_local.py --help` avec l'interpréteur du `.venv` pour vérifier les options du lanceur (notamment `--port` si disponible).

## 4. Utilisation de l'application

1. Créer un compte USER depuis la page d'inscription, ou se connecter avec le compte ADMIN créé précédemment.
2. Lors de la première connexion, générer le QR code MFA, le scanner avec une application TOTP puis saisir le code à six chiffres pour activer le second facteur.
3. Après authentification complète, accéder à la rubrique **Évaluation** et saisir un mot de passe fictif (72 caractères maximum).
4. Lancer l'évaluation, consulter le niveau de robustesse calculé et les recommandations proposées par le pipeline IA.
5. Avec un compte ADMIN, accéder à la rubrique **Administration** pour tester la gestion des comptes USER. Vérifier qu'un compte USER ordinaire ne peut pas accéder à cette rubrique.
6. Se déconnecter. Aux connexions suivantes, saisir les identifiants puis un nouveau code TOTP valide.

Utiliser exclusivement des comptes de démonstration et des mots de passe fictifs. Ne pas partager les QR codes MFA, les codes TOTP ou les identifiants de connexion.

## 5. Intelligence artificielle

Le modèle retenu est un Random Forest entraîné sur neuf caractéristiques numériques des mots de passe : longueur, nombre de minuscules, majuscules, chiffres et caractères spéciaux, diversité des types de caractères, proportion de caractères distincts, répétition maximale et présence d'une séquence prévisible.

### Pipeline d'évaluation

```mermaid
flowchart TD
    A[Mot de passe saisi] --> B[features.py : extraction des caractéristiques]
    B --> C[Random Forest entraîné]
    C --> D[Seuil de prédiction]
    D --> E[Contrôle de prudence]
    E --> F[Classification : Faible / Moyen / Fort]
    F --> G[Recommandations adaptées et affichage]
```

| Paramètre | Configuration |
| --- | --- |
| Modèle | Random Forest préentraîné |
| Nombre de caractéristiques | 9 |
| Classes | 0 : Faible ; 1 : Moyen ; 2 : Fort |
| Seuil de classification forte | 0,50 |
| Contrôle de prudence | Activé dans la configuration finale déclarée |
| Longueur maximale d'évaluation | 72 caractères |
| Bibliothèque d'inférence | scikit-learn |

Le service Flask réutilise `ai/src/features.py`, `ai/src/inference.py`, `ai/models/password_strength_rf.joblib` et `ai/models/model_config.json`. Le modèle et sa configuration sont chargés à la demande puis réutilisés dans le processus ; l'intégrité du modèle est vérifiée avant désérialisation. Le JSON constitue la référence effective des paramètres d'inférence.

L'outil zxcvbn a uniquement servi à générer des pseudo-étiquettes durant l'entraînement. Il n'est pas utilisé dans l'application web. Le modèle fournit une estimation de robustesse, et non une garantie absolue de sécurité : il peut commettre des erreurs de classification.

## 6. Architecture et technologies

| Couche | Technologies |
| --- | --- |
| Backend | Python, Flask, SQLAlchemy, SQLite |
| Frontend | Jinja2, HTML, CSS, Bootstrap local, JavaScript natif |
| Authentification et sécurité | Flask-Login, Flask-WTF, Flask-Limiter, Argon2id, Fernet, PyOTP |
| Intelligence artificielle | scikit-learn, Random Forest, Joblib, NumPy, Pandas |
| Tests et collaboration | Pytest, Git, GitHub |

```text
SecuLog/
├── ai/
│   ├── models/                  # Modèle entraîné et configuration
│   ├── src/                     # Extraction et pipeline d'inférence
│   ├── notebooks/               # Travaux scientifiques
│   └── reports/                 # Analyse des données et entraînement
├── web/
│   ├── app/                     # Modules Flask, interfaces et sécurité
│   ├── tests/                   # Tests automatisés et fixtures
│   ├── requirements.txt         # Dépendances de l'application
│   ├── requirements-inference.txt
│   ├── run.py                   # Point d'entrée Flask
│   └── run_local.py             # Lanceur HTTP local
├── docs/                        # Documentation technique
└── README.md
```

L'application web et le modèle s'exécutent dans le même processus Python, sans service IA distant.

## 7. Tests et validation

Serveur arrêté, depuis `web/` :

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m pip check
```

Pour vérifier spécifiquement le service IA :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_ai_contracts.py tests/test_ai_inference.py tests/test_evaluation.py -q
```

Les tests couvrent l'inscription, l'authentification, le MFA, les sessions, le RBAC, les protections web, le chargement du modèle, la conformité des prédictions, les recommandations, les erreurs et la confidentialité. Les fixtures IA contiennent uniquement des exemples synthétiques.

Les quatre étapes du sujet sont terminées :

- [x] Étape 01 — Préparation et analyse des données.
- [x] Étape 02 — Entraînement et évaluation du modèle Random Forest.
- [x] Étape 03 — Développement de l'application web sécurisée.
- [x] Étape 04 — Intégration réelle du modèle et validation fonctionnelle.

La suite complète de tests et le fonctionnement de l'application ont été validés localement par le binôme. Les commandes ci-dessus permettent de reproduire la validation sur un nouvel environnement.

## 8. Sécurité et confidentialité

- Les mots de passe **soumis pour évaluation** ne sont ni enregistrés, ni journalisés, ni conservés sous forme de hash ou de caractéristiques ; ils sont manipulés temporairement pour l'inférence.
- Les mots de passe **d'authentification** sont hachés avec Argon2id pour permettre les connexions ultérieures. Les secrets MFA sont chiffrés avec Fernet.
- Le MFA et les permissions sont contrôlés côté serveur. Les protections CSRF, la limitation de requêtes et la gestion des sessions restent actives.
- Le service refuse les sorties non conformes et ne fournit pas de résultat fictif si le modèle est indisponible.
- Ne jamais commiter les secrets, bases locales, environnements virtuels ou données personnelles.

Le lanceur fourni est réservé au développement HTTP sur `127.0.0.1`. Il ne doit pas être exposé sur un réseau public. Un déploiement réel nécessiterait notamment HTTPS avec certificat valide, cookies Secure, serveur WSGI et configuration de sécurité adaptée. Aucun déploiement de production ni audit exhaustif de sécurité n'est revendiqué.

## 9. Documentation technique

| Document | Contenu |
| --- | --- |
| [Architecture web](docs/ARCHITECTURE_WEB.md) | Modules, responsabilités et flux |
| [Installation web](docs/INSTALLATION_WEB.md) | Environnement, secrets, base et administration |
| [Contrats web](docs/CONTRATS_WEB.md) | Routes, rôles, sessions et évaluation |
| [Base de données](docs/DATABASE_WEB.md) | Modèle de données et migrations |
| [Sécurité web](docs/SECURITE_WEB.md) | Protections et limites |
| [Authentification et MFA](docs/auth-mfa/README.md) | Inscription, connexion, MFA et sessions |
| [Évaluation et RBAC](docs/evaluation-rbac/README.md) | Évaluation, permissions et administration |
| [Contrats communs IA](docs/integration-ia/CONTRATS_COMMUNS.md) | Contrats de l'intégration du modèle |
| [Service IA](docs/integration-ia/SERVICE_IA.md) | Chargement, inférence, erreurs et tests |
| [Confidentialité](docs/evaluation-rbac/CONFIDENTIALITE_ET_SECURITE.md) | Garanties de non-persistance |
| [Tests web](docs/TESTS_WEB.md) et [recette fonctionnelle](docs/RECETTE_FONCTIONNELLE_WEB.md) | Validation automatisée et manuelle |
| [Analyse des données](ai/reports/rapport_eda.md) | Étude du dataset et préparation |
| [Entraînement du modèle](ai/reports/rapport_entrainement.md) | Méthodologie et résultats expérimentaux |
| [Guide de reprise](docs/GUIDE_REPRISE_BINOME.md) | Procédures de collaboration et de reprise |

Certains documents retracent les phases intermédiaires du projet. Pour le lancement de la version livrée, suivre les commandes de ce README et la configuration présente dans le dépôt ; les anciennes références au simulateur et à ses scénarios ne s'appliquent plus.