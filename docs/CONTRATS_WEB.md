# SécuLog — Contrats techniques web

Référence intégrée · Clôture étape 03 (3.3.8)

## Organisation

- `feat/auth-mfa` : inscription, connexion, MFA, sessions et profil ; modules `auth/` et `mfa/`.
- `feat/evaluation-rbac` : évaluation, recommandations, permissions et administration ; modules `evaluation/` et `admin/`.
- La base commune (`models`, `security`, configuration, templates et styles communs) ne doit pas être modifiée sans coordination. Les tests spécifiques sont dans des fichiers distincts.
- Les routes sont déclarées dans les Blueprints existants. Les modules importent leurs propres routes après la création du Blueprint, sans imports croisés entre modules métier.

## Routes

| Méthode | URL | Endpoint |
|---|---|---|
| GET | `/` | `index` |
| GET, POST | `/auth/register` | `auth.register` |
| GET, POST | `/auth/login` | `auth.login` |
| POST | `/auth/logout` | `auth.logout` |
| GET | `/auth/profile` | `auth.profile` |
| GET, POST | `/mfa/setup` | `mfa.setup` |
| GET, POST | `/mfa/verify` | `mfa.verify` |
| GET, POST | `/evaluation/` | `evaluation.index` |
| GET | `/admin/` | `admin.index` |
| GET | `/admin/users/<int:user_id>/status/confirm` | `admin.confirm_status` |
| POST | `/admin/users/<int:user_id>/status` | `admin.set_active` |

Utiliser `url_for`, les formulaires POST avec jeton CSRF et des redirections après les mutations persistantes. Le statut d'un compte est explicitement fourni par le formulaire (`is_active`, valeur `0` ou `1`, validation serveur). Refuser toute modification d'un compte ADMIN via cette route. Ne pas accepter de rôle à l'inscription publique. La création des comptes ADMIN est une opération locale contrôlée via `flask --app run create-admin`, réservée aux personnes autorisées à accéder au terminal et à la base. Aucun endpoint HTTP ni argument de rôle à l’inscription ; aucun compte existant n’est promu. La commande partage la validation et le hachage Argon2id de l’inscription, exige la confirmation masquée du mot de passe et crée un compte actif sans MFA configuré ni session. La connexion complète et le MFA restent obligatoires.

## Identité et sessions

Modèle `User`, rôles `Role.USER` / `Role.ADMIN` (`USER`, `ADMIN`). L'identité est accessible via `current_user` : `id`, `username`, `role`, `is_admin`, `is_active`, `mfa_enabled`.

- `login_user()` seulement après validation du mot de passe et du MFA (y compris le premier code lors de l'activation).
- Avant MFA : session partielle `pending_user_id`, `pending_auth_at` (horodatage UTC Unix en secondes), `pending_session_token`, expiration après 5 minutes, vérification du compte actif et de l'état MFA sur chaque requête concernée. Aucun secret ou mot de passe dans la session.
- Nettoyer la session avant la connexion complète ; `remember=False`, session permanente avec durée de 30 minutes. Expiration absolue et révocation contrôlées côté serveur (`auth_sessions`). Une session partielle ne donne aucun accès privé.
- Déconnexion en POST avec CSRF, révocation des jetons du navigateur puis nettoyage de session. Permet aussi l’annulation d’une authentification partielle.
- Le chargeur `load_user` refuse un compte inexistant ou désactivé et exige une session serveur complète valide. La désactivation d'un compte USER révoque toutes ses sessions dans la transaction administrative, sans commit autonome du service de révocation. La réactivation ne restaure aucun jeton.
- Phase 3.3.4 : chaque changement effectif de statut incrémente `User.auth_epoch`. Le premier facteur retourne un instantané interne (ID, version et hash vérifié, éventuel nouveau hash), jamais envoyé au navigateur. La création PENDING valide ces valeurs et l'activité dans un UPDATE conditionnel, puis crée la session avant le commit unique. En cas de version obsolète, la connexion retourne le même 401 générique qu'un échec d'identifiants. Aucun changement direct de statut hors service administratif. La migration SQLite par `init-db` est obligatoire sur une ancienne base ; elle révoque les sessions héritées une seule fois.
- Visiteur : accueil, inscription, connexion. Authentification partielle : accueil, configuration/vérification MFA selon l'état. USER : évaluation et profil. ADMIN : mêmes droits et administration des comptes USER. Toutes les vérifications sont côté serveur.
- Routes privées (profil, évaluation, administration) : les décorateurs RBAC refusent toute présence d'un marqueur MFA partiel (`pending_user_id`, `pending_auth_at` ou `pending_session_token`) avec 401. Après nettoyage d'une identité incohérente, l'identité anonyme suit la règle générale.
- Identité anonyme ou rejetée : GET/HEAD redirige en 302 vers `auth.login`, sans paramètre `next` ni message flash ; POST et autres méthodes reçoivent 401 si les protections préalables (CSRF, taille, quotas) ne les ont pas déjà refusées. Un utilisateur authentifié sans permission ou avec un rôle inconnu reçoit 403. Aucune saisie n'est reprise dans l'URL de redirection. Une session partielle expirée qui conserve ses marqueurs reste refusée en 401 jusqu'au nettoyage par le parcours de connexion.

## Contrat d'évaluation

`web/app/modules/evaluation/services.py` : `evaluate_password(password: str) -> dict`.

Exemple fictif :

```json
{"strength":"medium","recommendations":["Augmenter la longueur du mot de passe."]}
```

`strength` : exclusivement `weak`, `medium`, `strong` ; libellés Faible, Moyen, Fort. `recommendations` : liste de chaînes. Le résultat n'est jamais accompagné du mot de passe évalué. Ne pas stocker les entrées, leurs hash ou caractéristiques dans la base, les sessions, les journaux, les URL ou le stockage navigateur. POST, CSRF, réponses no-store, aucun secret dans les erreurs ou messages flash. L'entrée ne doit pas être réaffichée après traitement.

Étape 03 : réponses fictives explicites, réservées aux tests/développement ; aucun faux résultat en déploiement. Étape 04 : adapter le pipeline existant sans réentraîner ni modifier sa logique ; pas de zxcvbn. Respecter `model_config.json` et les quatre fichiers IA (`password_strength_rf.joblib`, `model_config.json`, `features.py`, `inference.py`), à fournir et examiner avant toute implémentation IA.

## Navigation et templates

`base.html` hérité par les pages. `components/forms.html` fournit `render_field`. Les formulaires Flask-WTF incluent `form.hidden_tag()`. Les scripts et styles sont locaux, compatibles avec la CSP existante. Pas de scripts ni styles inline.

`components/nav_auth.html` appartient au lot authentification ; `components/nav_evaluation.html` au lot évaluation. Les deux fragments sont intégrés et utilisent les endpoints réels. Les liens privés ne sont affichés qu'après authentification ; les actions de déconnexion utilisent un formulaire POST protégé.

Styles communs auth/MFA dans `static/css/main.css`, et styles spécifiques `evaluation.css`, `admin.css`, `profile.css`. Chaque lot utilise ses dossiers de templates et ses propres fichiers JavaScript. Les ressources communes ne doivent pas être modifiées simultanément.

## Tests indépendants

`web/tests/conftest.py` fournit une base SQLite en mémoire, des comptes synthétiques, `client`, `user_client`, `admin_client` et `make_user`. Les clients authentifiés simulent une session complète seulement dans pytest. La protection CSRF reste active. Les tests réels d'authentification/MFA/session utilisent un client normal et la configuration de sécurité normale ; ils ne doivent pas s'appuyer sur les sessions simulées.

Les routes de test ne doivent jamais être enregistrées dans l'application normale. Aucun compte réel ni mot de passe réel dans les fixtures. Chaque lot teste ses autorisations, ses cas d'erreur et sa sécurité. Après fusion, tester les parcours complets, le refus d'accès avant MFA, le RBAC, l'expiration, la révocation et la confidentialité.

## Transport et CSRF (phase 3.3.5)

Le lancement de développement recommandé est `python run_local.py --scenario medium` depuis `web/`, sur HTTP 127.0.0.1:5001. Le jeton CSRF reste requis pour tous les POST protégés. En HTTP, la politique `no-referrer` reste applicable et le cookie de session n'a pas l'attribut Secure dans le lanceur local. En HTTPS, `same-origin`, HSTS et la vérification stricte du Referer sont conservés ; Secure doit être activé en configuration de déploiement. Un jeton invalide, absent ou issu d'une autre session est refusé dans les deux modes. En HTTPS, un référent absent ou d'une autre origine est aussi refusé (400). Les règles RBAC et les contrats métier restent inchangés.


Le service d’évaluation valide les recommandations par rapport au catalogue approuvé du backend actif. L’étape 04 devra adapter ce catalogue à la sortie réelle d’`inference.py` sans autoriser la réinjection de données sensibles. Voir [INTEGRATION_IA.md](INTEGRATION_IA.md).
