# Sécurité de SécuLog

## Objectifs et périmètre

Préserver la confidentialité des données, authentifier les utilisateurs avec deux facteurs, contrôler les autorisations côté serveur et ne jamais conserver un mot de passe soumis à l'évaluation. Le socle prépare les protections ; les parcours métier ne sont pas encore disponibles. Les tests du socle ne constituent pas un audit de sécurité complet.

## Protections communes

| Risque | Mécanisme | État du socle |
|---|---|---|
| Vol des mots de passe des comptes | Argon2id avec sel aléatoire | Utilitaire disponible |
| Vol des secrets MFA | Fernet, clé distincte hors Git | Utilitaire disponible |
| CSRF | Flask-WTF / CSRFProtect | Global, formulaires à raccorder |
| Force brute | Flask-Limiter | Extension initialisée ; limites métier à appliquer |
| Injection SQL | ORM SQLAlchemy et paramètres | Modèle disponible ; requêtes métier à contrôler |
| XSS | Échappement Jinja2 et CSP | Configuration commune ; templates futurs à contrôler |
| Clickjacking | X-Frame-Options DENY et frame-ancestors none | En-têtes communs |
| Mise en cache des secrets | Cache-Control: no-store | Appliqué aux réponses |
| Accès non autorisé | Flask-Login et RBAC | Chargeur disponible ; permissions métier à implémenter |
| Exposition de secrets | Variables d'environnement, erreurs génériques | Configuration commune ; journalisation métier à contrôler |

## Hachage et chiffrement

`app/security/passwords.py` expose `hash_password(password)`, `verify_password(password_hash, password)`, `needs_rehash(password_hash)`. Argon2id : time_cost=3, memory_cost=65536 Kio, parallelism=4, hash_len=32, salt_len=16. Un hash différent peut être obtenu pour deux mots de passe identiques grâce au sel. Ces paramètres devront être évalués selon les ressources disponibles. Ne jamais utiliser ces fonctions pour conserver un mot de passe évalué.

`app/security/encryption.py` expose `encrypt_secret(secret)` et `decrypt_secret(encrypted_secret)`, avec la clé `MFA_ENCRYPTION_KEY`. Le secret TOTP doit être récupérable pour la vérification des codes ; Fernet assure chiffrement et authenticité. Une clé perdue rend les secrets illisibles. Ne jamais stocker le secret en clair dans les sessions, les logs ou les messages flash.

## Authentification, MFA et sessions

Le socle utilise des cookies HttpOnly, SameSite=Lax, Secure en HTTPS, et Flask-Login avec session_protection=strong. La durée configurée est de 30 minutes pour une session permanente. Cela ne prouve pas encore que toutes les sessions expirent ou sont révoquées correctement.

À implémenter : authentification partielle de 5 minutes, contrôle de l'état du compte, activation MFA après premier TOTP correct, vérification TOTP avec protection atomique contre le rejeu, limitation par IP et compte/session, nettoyage de session, login_user uniquement après deux facteurs, déconnexion POST/CSRF, révocation durable après désactivation/réactivation. Les cookies Flask sont signés et lisibles côté client ; ne jamais y placer de secrets. Pas de remember-me.

## Limitation des requêtes

`app/extensions.py::limiter` utilise l'adresse IP distante. Stockage `memory://` pour le développement local monoprocessus. Les propositions sont 5 tentatives/minute pour inscription, connexion et MFA, 30 requêtes/minute pour évaluation. Le décorateur doit être appliqué aux routes réelles ; prévoir des contrôles supplémentaires par compte pour l'authentification et traiter les 429. Un stockage partagé est nécessaire pour une limitation cohérente entre plusieurs processus. Ne pas faire confiance aux en-têtes de proxy sans configuration explicite.

## En-têtes et erreurs

`app/security/headers.py` applique CSP (scripts, styles, polices et connexions locaux, images locales/data, pas de framing ni objets), X-Content-Type-Options: nosniff, X-Frame-Options: DENY, Referrer-Policy: no-referrer en HTTP et same-origin en HTTPS, Permissions-Policy désactivant caméra/micro/géolocalisation, Cache-Control: no-store et HSTS sous HTTPS. Éviter les scripts/styles inline et les CDN d'exécution.

`app/security/errors.py` gère les statuts 400, 401, 403, 404, 413, 429, 500 avec des messages génériques et un template commun, ou du texte si le rendu échoue. Les en-têtes de la réponse HTTP originale sont conservés. Ces messages ne suffisent pas à empêcher la fuite dans les logs : traiter les exceptions d'évaluation sans inclure la valeur reçue ni activer de débogueur en déploiement.

## Confidentialité de l'évaluation (obligatoire)

Utiliser POST et CSRF ; traiter le mot de passe uniquement le temps de la requête ; ne jamais le transmettre dans une URL, le renvoyer dans le HTML/JSON, le placer dans la session, les messages flash, le stockage navigateur, la base, les fichiers, les logs, ni le transmettre à un service externe. Ne pas persister ses hash ni ses caractéristiques. Éviter les outils de télémétrie capturant les corps de requête. Réinitialiser le champ après succès ou erreur ; les résultats ne contiennent que le niveau et des recommandations non sensibles. Ne pas prétendre garantir l'effacement physique de la mémoire Python. Le résultat est une estimation, pas une garantie de sécurité.

## Avant fusion et déploiement

Tester les accès directs, la CSRF, les tentatives de contournement MFA, le rejeu TOTP, la révocation, les permissions sur chaque action et l'absence de traces des valeurs synthétiques évaluées. Ne pas publier de comptes de test réels. Pour un déploiement : HTTPS, serveur WSGI adapté, clés protégées et stockage de limitation approprié. Une analyse de vulnérabilités des dépendances et un audit complémentaire restent recommandés ; pip check ne vérifie que les incompatibilités de dépendances.

## Phase 3.3.5 — Séparation HTTP local / HTTPS déployé

`run_local.py` lie le serveur de développement à 127.0.0.1 exclusivement, sans TLS ni débogueur, et désactive l'attribut Secure du cookie de session uniquement pour son processus. HttpOnly, SameSite=Lax, expiration, révocation, CSRF, MFA et RBAC ne changent pas. HTTP ne chiffre pas le transport : utiliser uniquement des données de test, jamais de service exposé au réseau.

`WTF_CSRF_ENABLED=True` et `WTF_CSRF_SSL_STRICT=True` sont explicites dans le socle. Le jeton CSRF est obligatoire en HTTP comme en HTTPS. En HTTPS, Flask-WTF exige aussi un Referer de même origine ; la politique `same-origin` permet ce référent sans le transmettre aux sites tiers. HSTS n'est envoyé que pour une requête reconnue comme HTTPS. En déploiement, configurer TLS, Secure et le frontal de confiance comme indiqué dans le guide d'installation. Ces paramètres ne mettent pas en place un déploiement réel.
