# SécuLog — Application web

Mini-projet de sécurité logicielle : conception d'une application web sécurisée pour l'évaluation de la robustesse des mots de passe par intelligence artificielle.

## État du projet

| Étape | État |
|---|---|
| 01 — Préparation des données | Terminée selon le binôme |
| 02 — Entraînement et évaluation IA | Terminée selon le binôme |
| 03 — Application web | Socle commun développé ; modules métier à réaliser |
| 04 — Intégration IA | À réaliser après validation de l'étape 03 |

La page d'accueil, les extensions Flask, le modèle User, les utilitaires de sécurité, les templates partagés et les fixtures constituent le socle commun. Les parcours d'inscription, de connexion, de MFA, d'évaluation et d'administration ne sont pas encore livrés par ce socle.

## Démarrage rapide (Windows / PowerShell)

Depuis la racine du dépôt, sur la branche contenant le socle :

```powershell
python -m venv web/.venv
.\web\.venv\Scripts\Activate.ps1
python -m pip install -r web/requirements.txt
python -m pip check
```

Si `web/.env` n'existe pas, le créer avec des clés locales uniques : voir [Installation](../docs/INSTALLATION_WEB.md). Ne jamais écraser les clés d'une installation existante.

```powershell
cd web
python -m flask --app run init-db
python -m pytest tests -q
# Facultatif si aucun compte ADMIN n'existe encore :
python -m flask --app run create-admin
python run_local.py --scenario medium
```

Ouvrir http://127.0.0.1:5001. Le serveur Flask intégré est réservé au développement local.

## Documentation

| Document | Contenu |
|---|---|
| [Installation](../docs/INSTALLATION_WEB.md) | Prérequis, environnement, secrets, lancement |
| [Architecture](../docs/ARCHITECTURE_WEB.md) | Organisation, flux, extensions, responsabilités |
| [Base de données](../docs/DATABASE_WEB.md) | Modèle User, contraintes, SQLite |
| [Sécurité](../docs/SECURITE_WEB.md) | Protections communes, limites et obligations |
| [Design](../docs/DESIGN_WEB.md) | Charte, templates, formulaires, composants |
| [Contrats techniques](../docs/CONTRATS_WEB.md) | Routes, rôles, sessions et interfaces |
| [Tests](../docs/TESTS_WEB.md) | Suite automatisée et validation manuelle |
| [Guide de développement](../docs/DEVELOPPEMENT_WEB.md) | Git, répartition et critères de fusion |
| [Intégration IA](../docs/INTEGRATION_IA.md) | Contrat et prérequis de l'étape 04 |

## Règles essentielles

- Les mots de passe des comptes sont hachés avec Argon2id ; les secrets MFA sont chiffrés.
- Les mots de passe soumis à l'évaluation ne sont jamais enregistrés ni journalisés, même hachés.
- Aucun réentraînement du modèle Random Forest ni utilisation de zxcvbn dans l'application.
- Aucun secret, base locale, environnement virtuel ou donnée de test réelle dans Git.

Les documents décrivent le socle construit au fil des phases 3.0.1 à 3.0.10. Le dernier résultat communiqué est `30 passed, 1 warning` ; après renommage de la fonction auxiliaire `test_config`, 29 tests sans cet avertissement sont attendus. La dernière version du code web n'a pas été fournie pour une inspection indépendante.

## Mode local et déploiement

`run_local.py` est le lanceur de développement HTTP limité à 127.0.0.1. Il ne modifie ni `.env` ni la base. Sans `--scenario`, l'évaluation simulée est désactivée. Le CSRF reste actif. Pour un futur déploiement HTTPS, utiliser le point d'entrée WSGI `run:app`, un certificat valide et des cookies Secure ; voir [Installation](../docs/INSTALLATION_WEB.md#6-deux-modes-distincts-phase-335). Ne pas déployer le lanceur local.


## Administration et recette intégrée

`python -m flask --app run create-admin` crée un nouvel ADMIN dans le terminal (saisie masquée, pas de promotion d'un compte existant). La première connexion impose le MFA. Voir [Installation](../docs/INSTALLATION_WEB.md#7-créer-un-administrateur-phase-336) et [Recette fonctionnelle](../docs/RECETTE_FONCTIONNELLE_WEB.md). Si un ADMIN existe déjà, il reste utilisable et la commande n'est pas obligatoire.
