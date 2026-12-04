# SécuLog — Profil utilisateur

> Document du lot auth/MFA conservé comme historique des tâches. Les nombres de tests intermédiaires et les travaux alors « à réaliser » décrivent la phase d’origine ; les références actuelles sont [Contrats](../CONTRATS_WEB.md), [Sécurité](../SECURITE_WEB.md), [Tests](../TESTS_WEB.md) et [Journal](../JOURNAL_INTEGRATION_WEB.md).

Étape 03 · Branche `feat/auth-mfa` · Tâche 08

## Périmètre

Le profil est en lecture seule. `GET /auth/profile` (`auth.profile`) est
accessible aux comptes USER et ADMIN pleinement authentifiés. L'identité
provient exclusivement de `current_user`, jamais d'un identifiant transmis
par le client. La route exige `login_required` et une session serveur valide.
La navigation `Mon profil` apparaît uniquement pour un utilisateur authentifié.
La déconnexion, la modification du mot de passe, de l'email et du MFA ne font
pas partie de cette tâche. Aucun changement du schéma SQLite ou des modules IA,
évaluation et administration.

## Interface : passeport de sécurité

- Bandeau bleu avec illustration vectorielle locale et identité SécuLog.
- Carte identité : avatar d'initiales, nom d'utilisateur, email, rôle, date de
  création et état actif du compte.
- Carte protections : Argon2id, MFA TOTP, rôle RBAC. Aucun score de robustesse du
  compte n'est calculé ni affiché. Le panneau décrit les mécanismes du projet,
  pas une certification de sécurité ou les résultats de l'évaluation IA.
- Carte session : début et échéance maximale de la session courante en UTC,
  lus depuis `AuthSession` (durée plafonnée à 30 minutes). Une révocation peut
  interrompre cette session avant cette échéance.
- Adaptation mobile, tablette et bureau ; titres hiérarchisés, SVG décoratifs,
  couleurs de la charte commune, aucune ressource externe ni JavaScript ajouté.

## Fichiers

- `web/app/modules/auth/routes.py` : route GET `profile`.
- `web/app/templates/components/nav_auth.html` : lien privé.
- `web/app/templates/auth/profile.html` : interface.
- `web/app/static/css/profile.css` : styles isolés chargés via `base.html`.
- `web/tests/test_profile.py` : tests fonctionnels et de sécurité.

## Sécurité et confidentialité

- Refus du visiteur, de l'authentification partielle, d'un compte désactivé,
  d'une session expirée, révoquée ou sans jeton serveur.
- Un ADMIN consulte son propre profil, pas celui d'un autre utilisateur.
- Les données rendues sont explicitement sélectionnées ; aucun hash de mot de
  passe, secret MFA, code, jeton de session ou empreinte de jeton dans la page.
- Auto-échappement Jinja pour les valeurs dynamiques, aucune utilisation de
  `safe` sur les données utilisateur.
- Réponses `Cache-Control: no-store` via le middleware commun et CSP existante.
- Aucune mutation de compte sur GET ; aucune route de modification du profil.
- Le contrôle des permissions administratives et d'évaluation reste dans les
  modules de l'autre lot ; le panneau ne remplace jamais les contrôles serveur.

## Validation

Depuis `web/` en PowerShell :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_profile.py -v
.\.venv\Scripts\python.exe -m pytest tests -q
```

15 cas supplémentaires attendus, total attendu 220 si le socle de 205 tests
est présent. Le test de méthodes HTTP désactive CSRF uniquement dans son
application de test pour isoler le refus 405 ; les autres tests gardent CSRF.
Les tests de session réels utilisent le mot de passe synthétique et TOTP via
les routes existantes. Les fixtures de comptes simulés restent propres à pytest.

Vérifier manuellement le lien Mon profil après MFA, l'affichage de son propre
compte USER et ADMIN, la disparition du lien avant authentification et le refus
d'accès direct sans session. Vérifier à 375, 768 et 1440 px, au clavier et dans
la console du navigateur (CSP, absence de débordement). Ne jamais utiliser de
vrais mots de passe ou secrets pour les tests automatisés.

La désactivation administrative et la déconnexion complète seront validées
avec leurs modules respectifs. Aucune fonctionnalité de modification de compte
n'est introduite dans ce lot.
