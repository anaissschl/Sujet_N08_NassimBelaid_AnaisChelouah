# Sécurité de SécuLog

## Objectifs et périmètre

Préserver la confidentialité des données, authentifier les utilisateurs avec deux facteurs, contrôler les autorisations côté serveur et ne jamais conserver un mot de passe soumis à l'évaluation. Les parcours métier sont intégrés et validés localement (504 tests rapportés). Cela ne constitue pas un audit de sécurité complet.

## Protections communes

| Risque | Mécanisme | État intégré |
|---|---|---|
| Vol des mots de passe des comptes | Argon2id avec sel aléatoire | Utilisé par les parcours réels |
| Vol des secrets MFA | Fernet, clé distincte hors Git | Utilisé par les parcours réels |
| CSRF | Flask-WTF / CSRFProtect | Global, formulaires POST protégés |
| Force brute | Flask-Limiter | Quotas appliqués aux routes |
| Injection SQL | ORM SQLAlchemy et paramètres | ORM et projections de lecture administrative |
| XSS | Échappement Jinja2 et CSP | CSP et templates locaux |
| Clickjacking | X-Frame-Options DENY et frame-ancestors none | En-têtes communs |
| Mise en cache des secrets | Cache-Control: no-store | Appliqué aux réponses |
| Accès non autorisé | Flask-Login et RBAC | Session serveur et décorateurs RBAC |
| Exposition de secrets | Variables d'environnement, erreurs génériques | Erreurs génériques et tests de confidentialité |

## Hachage et chiffrement

`app/security/passwords.py` expose `hash_password(password)`, `verify_password(password_hash, password)`, `needs_rehash(password_hash)`. Argon2id : time_cost=3, memory_cost=65536 Kio, parallelism=4, hash_len=32, salt_len=16. Un hash différent peut être obtenu pour deux mots de passe identiques grâce au sel. Ces paramètres devront être évalués selon les ressources disponibles. Ne jamais utiliser ces fonctions pour conserver un mot de passe évalué.

`app/security/encryption.py` expose `encrypt_secret(secret)` et `decrypt_secret(encrypted_secret)`, avec la clé `MFA_ENCRYPTION_KEY`. Le secret TOTP doit être récupérable pour la vérification des codes ; Fernet assure chiffrement et authenticité. Une clé perdue rend les secrets illisibles. Ne jamais stocker le secret en clair dans les sessions, les logs ou les messages flash.

## Authentification, MFA et sessions

Cookies HttpOnly, SameSite=Lax et Secure en HTTPS ; Flask-Login en mode strong hors tests. Le premier facteur crée une session PENDING de 5 minutes. Le TOTP (6 chiffres, période courante de 30 secondes) est obligatoire : consommation atomique de la session partielle, enregistrement du dernier pas accepté, création d'une session AUTHENTICATED de 30 minutes absolues, puis `login_user`. Les jetons aléatoires sont hachés en SHA-256 dans `auth_sessions`. Le cookie Flask est signé, non chiffré ; jamais de mot de passe ou de secret MFA en clair dans le cookie. Pas de remember-me.

Le chargeur exige une session serveur valide et un compte actif avec MFA. Le RBAC refuse les marqueurs partiels, les rôles inconnus et les opérations ADMIN effectuées par USER. La déconnexion POST révoque les sessions présentées par le navigateur. La désactivation administrative incrémente `auth_epoch` et révoque toutes les sessions du compte dans la même transaction. Une réactivation incrémente aussi la version et ne restaure pas de jeton. La création PENDING vérifie atomiquement le statut, le hash et la version du compte ; une preuve antérieure à un changement de statut est rejetée. Une opération déjà autorisée et en cours ne peut pas être annulée rétroactivement.

## Limitation des requêtes

| Route / groupe | Quota POST |
|---|---|
| Inscription | 5/minute par IP |
| Connexion | 5/minute par IP et 10/15 minutes par email normalisé haché |
| MFA setup + verify (quota partagé) | 5/minute par IP et 10/15 minutes par compte pour une session partielle valide |
| Évaluation | 30/minute par IP |

Corps HTTP limité à 16 Kio. Stockage `memory://`, stratégie fenêtre fixe ; les compteurs disparaissent au redémarrage. Prévoir un stockage partagé en multiprocessus et un frontal de confiance pour la détermination de l'IP. Ne pas faire confiance à des en-têtes de proxy arbitraires.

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


## Provisionnement ADMIN et limites restantes

`create-admin` est réservé au terminal autorisé : même validation et hachage que l'inscription, saisie masquée confirmée, doublon refusé sans promotion, MFA obligatoire. L'inscription publique impose USER. Aucun mécanisme de récupération MFA ou de rotation de clé n'est livré. L'étape 04, le TLS réel et la sécurité d'exploitation doivent être validés séparément. Voir [Bilan](BILAN_ETAPE_03.md).
