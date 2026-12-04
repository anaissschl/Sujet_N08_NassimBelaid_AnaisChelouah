# SécuLog — Vérification TOTP (tâche 05)

> Document du lot auth/MFA conservé comme historique des tâches. Les nombres de tests intermédiaires et les travaux alors « à réaliser » décrivent la phase d’origine ; les références actuelles sont [Contrats](../CONTRATS_WEB.md), [Sécurité](../SECURITE_WEB.md), [Tests](../TESTS_WEB.md) et [Journal](../JOURNAL_INTEGRATION_WEB.md).

## Parcours

Après validation du mot de passe Argon2id, un compte actif déjà enrôlé est
redirigé vers GET `/mfa/verify`. La session serveur PENDING est obligatoire
(5 minutes maximum). GET affiche un formulaire sans secret ni QR code.
POST `/mfa/verify` exige CSRF et un code ASCII de six chiffres. Le secret
Fernet existant est déchiffré uniquement côté serveur. PyOTP calcule le code
pour le pas UTC courant (30 secondes), comparé avec `hmac.compare_digest`.
Aucune fenêtre de tolérance supplémentaire; synchroniser l'horloge du téléphone.

Le service commun `_complete_totp` est appelé par `activate_enrollment` et
`verify_totp`, avec des états MFA attendus opposés. La vérification ne modifie
ni le secret, ni le rôle, ni l'état `mfa_enabled`. Le code n'est pas enregistré.
L'activation et la vérification partagent le contrôle SQL conditionnel
`mfa_last_used_step IS NULL OR mfa_last_used_step < step`. La consommation
conditionnelle du PENDING, la mise à jour du pas et la création d'une session
AUTHENTICATED de 30 minutes sont dans la même transaction. En cas d'échec,
rollback complet. La session Flask est renouvelée après le commit et
`login_user(remember=False)` n'est appelé qu'après les deux facteurs.
Les autres sessions partielles restent valides après une vérification, mais
ne peuvent pas accepter le même pas TOTP. Elles peuvent accepter un pas ultérieur.

## Réponses et limites

- GET autorisé : 200. POST valide : 303 vers l'accueil.
- Format ou CSRF invalide : 400. Code incorrect, expiré ou déjà utilisé : 401.
- Session partielle absente, révoquée, expirée ou compte désactivé : 303 vers login.
- Compte non enrôlé : 303 vers setup; compte déjà authentifié : 403.
- Secret corrompu ou erreur SQL : 500 générique, aucun remplacement du secret.
- POST verify : 5/minute/IP et 10/15 minutes/compte (429 si dépassé),
  compteurs distincts de setup. Stockage des limites en mémoire comme auparavant.
- Pas de code réaffiché, pas de secret/QR dans les réponses de vérification,
  pas de journalisation volontaire de secrets/codes. Cache-Control no-store.

## Validation

Depuis `web/` :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_mfa_verification.py -v
.\.venv\Scripts\python.exe -m pytest tests -q
```

La suite couvre le parcours réel, les refus, les rôles, la rotation de session,
le rejeu séquentiel sur deux clients, les limites et le rollback. La tâche 06
approfondira les tests de concurrence réelle sur SQLite et les cas limites de
rejeu. La déconnexion et le raccordement de la révocation administrative restent
à réaliser. Pour tester une nouvelle connexion manuellement sans déconnexion,
utiliser une fenêtre privée ou un autre profil de navigateur et attendre un
nouveau pas TOTP si le code actuel a déjà été accepté.
