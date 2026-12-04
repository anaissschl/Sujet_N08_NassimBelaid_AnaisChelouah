## Sessions partielles

La connexion crée une session serveur PENDING
après vérification du mot de passe avec Argon2id.

Le jeton est généré avec secrets.token_urlsafe(32).
Seule son empreinte SHA-256 est stockée dans SQLite.

La durée maximale est de cinq minutes.

Une nouvelle connexion révoque la précédente
session partielle du navigateur.

Les sessions partielles ne donnent aucun accès
aux fonctionnalités privées.

Le module app/security/auth_sessions.py fournit
les mécanismes partagés entre Auth et MFA.

La consommation atomique de la session partielle
et la création d'une session complète seront
intégrées lors de la validation du MFA.