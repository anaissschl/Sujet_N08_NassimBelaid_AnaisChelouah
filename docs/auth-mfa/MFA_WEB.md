# SécuLog — Authentification multifacteur (MFA)

> Document du lot auth/MFA conservé comme historique des tâches. Les nombres de tests intermédiaires et les travaux alors « à réaliser » décrivent la phase d’origine ; les références actuelles sont [Contrats](../CONTRATS_WEB.md), [Sécurité](../SECURITE_WEB.md), [Tests](../TESTS_WEB.md) et [Journal](../JOURNAL_INTEGRATION_WEB.md).

## Configuration du MFA (tâche 03)

Après validation Argon2id, un compte non activé est redirigé vers
`/mfa/setup`. La session partielle serveur doit être valide, non révoquée,
non expirée (5 minutes maximum) et associée à un compte actif.

- GET `/mfa/setup` affiche le bouton de génération, ou le QR déjà préparé.
- POST `/mfa/setup` requiert un jeton CSRF et est limité à 5 requêtes/minute/IP.
- PyOTP génère une clé Base32 aléatoire de 32 caractères (160 bits).
- Fernet chiffre la clé avant stockage dans `users.mfa_secret_encrypted`.
- Une mise à jour conditionnelle n'autorise l'écriture que si le compte est actif,
  le MFA non activé, le secret absent et la session partielle toujours valide.
- Une redirection HTTP 303 suit le POST ; les consultations ne mutent pas la base.
- Le QR code PNG est généré en mémoire par QRCode, avec un URI TOTP local :
  émetteur SécuLog, identifiant email, SHA-1, 6 chiffres, période de 30 secondes.
- La clé de configuration est également affichable pour la saisie manuelle.
  Le secret est donc volontairement accessible à l'utilisateur pendant son
  parcours d'enrôlement : ne jamais partager le QR, la clé ou une capture.
- Le QR n'est ni écrit sur disque ni servi par un fournisseur externe. Il est
  intégré au HTML en data URI, compatible avec la CSP existante.
- Réponses `Cache-Control: no-store`. Pas de clé, URI TOTP ou QR dans les cookies,
  messages flash ou journaux applicatifs. HTTPS indispensable hors localhost.
- Rechargements, POST répétés et nouvelles connexions partielles conservent
  la clé préparée. Aucun renouvellement automatique d'une clé existante.
- Un compte déjà activé est redirigé vers `/mfa/verify`, sans révéler son secret.
- Un secret corrompu produit une erreur générique ; pas de remplacement silencieux.

## État après la tâche 03

`mfa_enabled` reste faux et `mfa_last_used_step` reste NULL pour les nouveaux comptes.
Aucune session complète n'est créée. Aucun code TOTP n'est accepté. La page de
vérification reste provisoire pour les comptes déjà configurés. La confirmation
initiale, la consommation atomique de la session partielle, la validation TOTP
et la protection contre le rejeu sont les prochaines tâches. Le secret non activé
reste chiffré en base après expiration de la session, pour reprendre la configuration
avec les mêmes informations lors d'une nouvelle connexion.

## Fichiers

- `web/app/modules/mfa/forms.py` : formulaire de génération.
- `web/app/modules/mfa/services.py` : préparation et représentation du secret.
- `web/app/modules/mfa/routes.py` : contrôle d'accès et orchestration HTTP.
- `web/app/templates/mfa/setup.html` : interface de configuration.
- `web/tests/test_mfa_setup.py` : 13 tests supplémentaires attendus.

## Validation

Depuis `web/`, avec l'environnement virtuel web :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_mfa_setup.py -v
.\.venv\Scripts\python.exe -m pytest tests -q
```

Résultats à confirmer dans l'environnement local. Vérifier manuellement le scan
avec une application TOTP, l'absence de renouvellement après actualisation,
l'expiration de la session et l'absence d'authentification complète.

## Activation initiale (tâche 04)

La page `/mfa/setup` affiche le formulaire du premier code TOTP après
préparation du secret. L'action POST `activate` requiert un CSRF valide,
une session partielle vivante, un compte actif et un secret préparé.
Seul un code ASCII de six chiffres de la période courante (30 secondes)
est accepté. Le code est comparé sans le stocker, puis son pas temporel
est mémorisé dans `mfa_last_used_step`.

Dans une seule transaction SQLite : consommation conditionnelle de la
session partielle, activation conditionnelle du compte, révocation des
autres sessions partielles de ce compte et création d'une session complète
avec un nouveau jeton aléatoire. Tout échec annule l'ensemble des écritures.
`login_user(remember=False)` n'est appelé qu'après réussite du commit;
le cookie précédent est nettoyé et la nouvelle session est permanente.
Le chargeur Flask-Login exige désormais une session serveur valide de
30 minutes au maximum et un compte actif avec MFA activé. L'activation
réussie redirige vers l'accueil; aucun QR n'est accessible après activation.

Les POST de configuration et d'activation partagent les limites de
5/minute/IP et 10/15 minutes/compte. Les GET n'en consomment pas.
Les erreurs ne réaffichent pas le code saisi. La clé TOTP et le QR restent
visibles uniquement pendant l'enrôlement autorisé. La protection atomique
sur le premier code ne remplace pas la future protection de `/mfa/verify`.
La vérification lors des connexions suivantes et la déconnexion sont
encore à réaliser. Le service de désactivation du binôme devra appeler
`revoke_user_sessions` dans la même transaction que la désactivation.

Les fixtures USER/ADMIN existantes conservent leur interface; uniquement
sous pytest, elles créent une session serveur synthétique pour simuler
l'identité. Les tests d'activation utilisent le vrai parcours HTTP.

Tests complémentaires : `web/tests/test_mfa_activation.py` (20 cas prévus).
Résultats à confirmer localement avec pytest.
