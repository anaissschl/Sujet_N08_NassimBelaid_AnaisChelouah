# Tests et validation du socle web

## Exécution

Activer web/.venv puis, depuis la racine :

```powershell
cd web
python -m pytest tests -v
# Mode concis
python -m pytest tests -q
```

Pour n'exécuter qu'un fichier : `python -m pytest tests/test_security.py -v`.

## Couverture actuelle prévue

| Fichier | Cas | Objectifs |
|---|---:|---|
| test_models.py | 1 | Création User, défauts, compte désactivé, chargeur |
| test_security.py | 9 | Argon2id, Fernet, CSRF, rate limiting, en-têtes, erreurs |
| test_templates.py | 4 | Accueil, CSS local, erreur graphique, CSP |
| test_contracts.py | 4 | Visiteur, USER, ADMIN, compte désactivé |
| test_foundation.py | 11 | Factory, init-db, absence des routes de test, HTTPS, clés, contraintes SQL |
| Total | 29 | Après correction du nom de la fonction auxiliaire |

Dernière sortie communiquée (30 novembre 2026) : `30 passed, 1 warning in 1.44s`. L'avertissement PytestReturnNotNoneWarning concerne `test_config()`, une fonction de construction de configuration renvoyant un dictionnaire, collectée à tort comme test. Renommer cette fonction et ses deux appels en `build_test_config()` dans test_foundation.py. Le résultat attendu est `29 passed` sans cet avertissement ; il n'a pas encore été communiqué dans la conversation au moment de cette documentation.

## Isolation

`conftest.py` crée une application de test avec SQLite en mémoire et clés synthétiques. Fixtures `app`, `make_user`, `user`, `admin`, `client`, `user_client`, `admin_client`. FlaskLoginClient permet de simuler les sessions complètes ; SESSION_PROTECTION=None uniquement pour cette simulation. CSRF reste active. Les tests auth/MFA/session réels doivent passer par le parcours réel, sans cette simulation et avec la protection normale. La route `/__test__/identity` n'existe que dans la fixture. Les routes `/test-limiter` et `/test-csrf` n'existent que dans les tests correspondants.

## Validation manuelle

Depuis web/, lancer `python run.py` puis vérifier :

| URL locale | Attendu |
|---|---|
| / | 200, accueil |
| /unknown | 404, page graphique |
| /static/css/main.css | 200 |
| /static/vendor/bootstrap/bootstrap.min.css | 200 |
| /static/js/main.js | 200 |
| /__test__/identity | 404 |

Dans un autre terminal : `curl.exe -I http://127.0.0.1:5000` pour vérifier les en-têtes. HSTS n'est attendu que sous HTTPS. Vérifier la console et l'affichage à 375, 768, 1440 px.

Depuis la racine :

```powershell
python -m pip check
git check-ignore web/.env web/.venv/ web/instance/app.sqlite3
git ls-files -- web/.env web/.venv/ web/instance/
git diff main -- ai/
git status
```

Les deux dernières commandes de comparaison/liste de fichiers sensibles doivent montrer respectivement aucune modification IA et aucun fichier sensible suivi. Vérifier explicitement que .env.example est suivi. Une fois le socle fusionné, utiliser le commit de référence IA f24418d pour vérifier sa préservation si nécessaire.

## Tests des futurs modules

Auth/MFA : inscription valide/invalide, doublons, hash, erreur générique, limitation, TOTP valide/invalide/expiré/rejoué, compte désactivé, accès refusé avant MFA, expiration et révocation, logout POST/CSRF.

Évaluation/RBAC : accès anonyme et partiel refusé, USER autorisé à évaluer mais pas administrer, ADMIN autorisé, mutation protégée, refus de modification des ADMIN, résultats fictifs clairement identifiés, valeur d'entrée absente du HTML, des sessions, logs et données persistées, validation des entrées et gestion des erreurs.

Étape 04 : égalité des classes avec le pipeline original pour les mêmes entrées synthétiques, seuil et contrôle de prudence conformes à la configuration, recommandations, limites d'entrée, indisponibilité du modèle, confidentialité. Les tests ne doivent contenir que des données fictives. Cette suite ne remplace pas un audit complet.
