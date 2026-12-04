# SécuLog — Cycle de vie sécurisé des sessions

Branche `feat/auth-mfa` · Étape 03 · Tâche 07

## 1. Architecture existante

`AuthSession` (`auth_sessions`) associe un utilisateur à une empreinte SHA-256 d'un jeton aléatoire (`secrets.token_urlsafe(32)`). La table contient l'état, les dates UTC de création et d'expiration et, le cas échéant, la date de révocation. Le jeton brut est conservé uniquement dans le cookie Flask signé, qui n'est pas chiffré. Ne jamais journaliser les jetons, mots de passe, codes TOTP, clés ou cookies.

| État | Durée absolue | Accès |
|---|---|---|
| PENDING | 5 minutes après le premier facteur | Configuration/vérification MFA uniquement, aucun accès privé |
| AUTHENTICATED | 30 minutes après le MFA | Selon les permissions RBAC |
| Expiré ou révoqué | Aucun | Nouvelle authentification nécessaire |

Le passage vers AUTHENTICATED exige la validation du MFA : consommation atomique de la session PENDING, mise à jour du pas TOTP, création d'une nouvelle session et nouveau jeton. `login_user(..., remember=False)` intervient après le commit. L'identité Flask-Login seule ne constitue pas une session valide.

## 2. Contrôles côté serveur

`web/app/security/auth_sessions.py` :

- `get_pending_session()` : vérifie le jeton, l'identifiant, l'horodatage du cookie, l'état, les dates, la révocation et le compte actif. Les routes MFA contrôlent en plus l'état d'activation.
- `get_authenticated_session(user_id)` : vérifie un identifiant valide, le jeton complet, l'absence d'état partiel, la correspondance avec le compte, le type AUTHENTICATED, les dates, l'absence de révocation, le compte actif et le MFA activé. Le chargeur `load_user()` l'appelle à chaque nouvelle requête nécessitant l'identité.
- Hors contexte de requête, les deux fonctions refusent l'authentification au lieu d'accéder au proxy Flask `session`.
- À l'instant exact de l'expiration, la session est refusée. La durée maximale calculée à partir de `created_at` reste opposable, même si `expires_at` est prolongé par erreur. L'activité utilisateur ne prolonge pas la durée côté serveur.

## 3. Cookie et navigation

`SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE='Lax'`, `SESSION_COOKIE_SECURE=True` par défaut (désactivation réservée au développement HTTP local). En production : HTTPS, clé de signature protégée, `remember=False`, pas de données sensibles dans le cookie. Les réponses utilisent `Cache-Control: no-store`.

`SESSION_REFRESH_EACH_REQUEST=False` évite le renouvellement automatique du cookie permanent sur une requête sans modification de session. Flask peut néanmoins réémettre un cookie lorsqu'un flash, le CSRF ou d'autres données changent : seule l'expiration absolue côté serveur fait autorité.

Le hook `discard_invalid_full_cookie()` du blueprint Auth retire les marqueurs de connexion et les jetons d'un cookie complet invalide, y compris en cas d'état mixte. Il préserve les messages flash et le CSRF et demande l'effacement d'un éventuel cookie remember-me. Le nettoyage des sessions partielles isolées reste assuré par les routes login et MFA, sans changer les règles d'inscription existantes.

## 4. Révocation

`revoke_current_sessions()` révoque uniquement les jetons PENDING/AUTHENTICATED présentés par le navigateur courant. Il ne valide pas une requête HTTP à lui seul et ne réalise ni commit, ni logout, ni nettoyage du cookie. La future route POST de déconnexion (tâche 09) doit assurer le CSRF, appeler cette fonction, effectuer le commit, puis effacer l'identité Flask-Login et la session. Un ancien cookie copié est refusé après révocation effective. Les autres appareils restent connectés.

`revoke_user_sessions(user_id)` révoque toutes les sessions non révoquées du compte, quel que soit leur état. Les deux fonctions sont idempotentes et renvoient le nombre de lignes modifiées. Elles participent à la transaction de l'appelant. Un recul de l'horloge ne doit pas exclure une session de la révocation : `revoked_at` est fixé au maximum de `created_at` et de l'heure courante, pour respecter la contrainte de la table. Une session révoquée demeure inutilisable.

## 5. Contrat d'intégration administrative (binôme)

Le module admin appartient à `feat/evaluation-rbac`. Après vérification des permissions ADMIN, du CSRF, de la cible USER et du statut souhaité, la désactivation doit intégrer la révocation **dans la même transaction**. Exemple de principe, à adapter au service réel :

```python
from app.extensions import db
from app.security.auth_sessions import revoke_user_sessions

try:
    target.is_active = False
    revoke_user_sessions(target.id)
    db.session.commit()
except Exception:
    db.session.rollback()
    raise
```

La réactivation ne doit jamais annuler les dates de révocation. Tester après fusion : sessions complète et partielle ouvertes avant désactivation, désactivation puis réactivation sans utiliser les anciens cookies entre les deux, refus des deux anciens cookies. Un compte différent doit conserver ses sessions. Le service de révocation est livré, mais la route admin réelle et la concurrence entre une désactivation et une connexion en cours restent à vérifier après intégration. Ne pas présenter cette intégration comme déjà validée.

## 6. Tests

Depuis `web/`, avec l'environnement virtuel web activé :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_session_lifecycle.py -v
.\.venv\Scripts\python.exe -m pytest tests -q
```

15 nouveaux cas : limites exactes 5/30 min, absence de rafraîchissement automatique du cookie, cinq identités invalides, date future, durée maximale serveur, révocation individuelle avec rejeu et isolation des appareils, annulation de la transaction sur session partielle, révocation globale suivie d'une réactivation, révocation après recul de l'horloge, contrôle sans contexte HTTP. Les tests utilisent des comptes synthétiques et le vrai parcours mot de passe + TOTP pour les connexions complètes ; les services de révocation sont invoqués directement avant que les routes de déconnexion et d'administration ne soient raccordées.

Total attendu si les 190 cas précédents sont présents : 205. Résultats à confirmer localement. Les tests ne touchent pas la base de développement.

## 7. Limites et suite

- Les sessions expirées ou révoquées restent en base ; aucune purge automatique des données n'est introduite ici. Une politique de conservation pourra être définie ultérieurement.
- Le temps serveur doit rester correctement synchronisé. Les protections contre un recul d'horloge dans la révocation ne constituent pas une horloge monotone persistante.
- Les requêtes déjà autorisées avant une révocation ne sont pas interrompues rétroactivement ; les requêtes suivantes sont refusées. Le contrôle de concurrence des opérations sensibles est à vérifier lors de l'intégration.
- Le profil et la route de déconnexion restent les tâches 08 et 09. Pas de changement du modèle IA, du schéma SQLite ou des dépendances.