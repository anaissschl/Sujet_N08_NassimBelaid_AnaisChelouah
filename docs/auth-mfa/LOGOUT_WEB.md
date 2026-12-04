# Déconnexion sécurisée — tâche 09

> Document du lot auth/MFA conservé comme historique des tâches. Les nombres de tests intermédiaires et les travaux alors « à réaliser » décrivent la phase d’origine ; les références actuelles sont [Contrats](../CONTRATS_WEB.md), [Sécurité](../SECURITE_WEB.md), [Tests](../TESTS_WEB.md) et [Journal](../JOURNAL_INTEGRATION_WEB.md).

## Périmètre

Branche `feat/auth-mfa`. La route `auth.logout` (`POST /auth/logout`) ferme les
sessions présentées par le navigateur courant. Elle ne déconnecte pas les autres
appareils et ne modifie ni le compte, ni le secret MFA, ni le dernier pas TOTP.
Aucune nouvelle table, migration ou dépendance.

## Cycle de traitement

1. Flask-WTF contrôle le CSRF global avant l'exécution de la route.
2. `revoke_current_sessions()` révoque les jetons PENDING/AUTHENTICATED présents
   dans la session signée, en recherchant leurs empreintes SHA-256.
3. `db.session.commit()` rend la révocation durable. Sur `SQLAlchemyError`,
   rollback et réponse 500 générique, sans annoncer une déconnexion réussie.
4. `logout_user()` puis `session.clear()` retirent l'identité Flask-Login, les
   jetons, l'ancien CSRF et les autres données de session. Le marqueur
   `_remember = "clear"` demande à Flask-Login de supprimer un éventuel ancien
   cookie remember-me. Un nouveau cookie anonyme peut contenir le message flash.
5. Redirection HTTP 303 vers `auth.login`, sans destination externe contrôlable.

Le hook `discard_invalid_full_cookie()` laisse la route logout traiter ses
jetons avant de les effacer, même si le compte ou la session n'est plus valide.
Les autres routes conservent le nettoyage normal. La route n'utilise pas
`login_required` : l'annulation d'une connexion partielle et un POST anonyme
avec CSRF valide doivent également être possibles. Les appels répétés ne
réactivent aucune session et ne modifient pas la date de révocation existante.

## Interface

Le macro local `components/logout_form.html` crée un formulaire POST avec un
champ CSRF et un bouton accessible. Il est utilisé dans la navigation (compte
connecté), le panneau session du profil et les pages MFA (annulation).
L'annulation d'une configuration MFA conserve le secret déjà préparé ; elle
ne désactive pas le MFA. La prochaine connexion reprend le parcours normal.
Aucun JavaScript, CSS externe ou lien GET de déconnexion.

## Contrat HTTP

| Situation | Résultat |
| --- | --- |
| POST avec CSRF valide | 303 vers `/auth/login` |
| CSRF absent ou invalide | 400, aucune révocation |
| GET | 405, aucune révocation |
| Échec de persistance | 500 générique, rollback |
| Cookie ancien après révocation | Accès privé refusé |

`Cache-Control: no-store` reste appliqué. Les jetons et secrets ne doivent pas
être journalisés. La route ne reçoit pas d'identifiant de compte à révoquer.
La protection couvre les nouvelles requêtes utilisant les jetons révoqués ;
elle ne peut pas annuler une opération déjà autorisée et en cours. Si une
validation MFA concurrente a déjà consommé le jeton partiel et créé un nouveau
jeton, une annulation envoyée avec l'ancien cookie ne révoque pas ce nouveau
jeton. La révocation globale lors de la désactivation administrative relève
du service `revoke_user_sessions()` et de l'intégration du module admin.

## Tests

Depuis `web/` sous PowerShell :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_logout.py -v
.\.venv\Scripts\python.exe -m pytest tests -q
```

15 cas attendus : USER et ADMIN après MFA réel, rejeu de cookie, indépendance
des appareils, annulation setup/verify, CSRF absent/invalide, GET, répétition,
rollback, jeton expiré, suppression remember-me, paramètres ignorés et formulaires.
Objectif global : 235 tests si les 220 tests précédents sont présents.

Test manuel : se connecter, ouvrir le profil, fermer la session, constater le
retour à la connexion ; essayer le profil directement ; se reconnecter avec un
nouveau TOTP ; annuler une connexion avant MFA ; vérifier qu'un autre navigateur
connecté reste authentifié. Les tests utilisent une base isolée et des données
fictives, pas la base de développement.
