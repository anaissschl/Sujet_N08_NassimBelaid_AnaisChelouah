# Limitation des tentatives — Authentification et MFA

> Document du lot auth/MFA conservé comme historique des tâches. Les nombres de tests intermédiaires et les travaux alors « à réaliser » décrivent la phase d’origine ; les références actuelles sont [Contrats](../CONTRATS_WEB.md), [Sécurité](../SECURITE_WEB.md), [Tests](../TESTS_WEB.md) et [Journal](../JOURNAL_INTEGRATION_WEB.md).

## Périmètre

Tâche 10, branche `feat/auth-mfa`. Flask-Limiter 4.1.1. Pas de migration ni de dépendance supplémentaire pour le développement local. L'évaluation et l'administration restent sous la responsabilité du module concerné.

## Quotas

| Requête POST | IP distante | Identifiant |
|---|---|---|
| `/auth/register` | 5/minute | — |
| `/auth/login` | 5/minute | 10/15 minutes par email normalisé |
| `/mfa/setup` (génération, activation) et `/mfa/verify` | 5/minute en commun | 10/15 minutes en commun par compte |

Les scopes `mfa-ip` et `mfa-account` sont partagés entre les deux routes avec `limiter.shared_limit`. Une nouvelle session partielle ou un autre navigateur ne remet pas le compteur du compte à zéro. Un changement d'adresse IP ne suffit pas pour contourner ce compteur. Le quota de connexion est distinct du quota MFA.

Les clés d'identification de connexion sont les empreintes SHA-256 des emails normalisés ; ce sont des pseudonymes, pas une anonymisation. Le mot de passe, le code TOTP, le secret MFA et les jetons ne sont pas utilisés comme clés. La clé MFA `account:<id>` est calculée uniquement à partir d'une session partielle serveur valide (`get_pending_session()`). Sinon, `anonymous:<IP>` est utilisé. Un cookie expiré ou révoqué ne consomme donc pas le quota d'un compte, mais reste limité par IP.

`get_remote_address()` utilise l'adresse distante fournie par le serveur WSGI. Ne pas accepter directement les valeurs `X-Forwarded-For` de clients non fiables. Un proxy de confiance nécessite une configuration explicite du nombre de sauts et une protection réseau adaptée.

## Comptage et réponses

Les requêtes POST atteignant le limiteur consomment le quota, qu'elles soient valides ou non et qu'elles réussissent ou échouent. Un POST refusé en amont par CSRF peut ne pas être compté. Les GET, le profil et la déconnexion ne consomment pas ces quotas. La déconnexion doit rester possible même lorsque le quota MFA est atteint.

La stratégie `fixed-window` utilise une fenêtre fixe à partir du premier hit. Le dépassement renvoie HTTP 429, le message générique existant, `Retry-After` en secondes et les en-têtes X-RateLimit. Ces en-têtes décrivent la limite sélectionnée par Flask-Limiter, pas tous les compteurs. `Cache-Control: no-store` est conservé. Le délai varie selon le quota atteint ; ne pas afficher de délai arbitraire côté client.

## Configuration et limites connues

- `RATELIMIT_STORAGE_URI=memory://` : développement et tests dans un seul processus. Les compteurs sont perdus au redémarrage et ne sont pas partagés entre workers.
- Déploiement multi-worker : prévoir un backend partagé compatible, par exemple Redis, avec client adapté, accès réseau protégé, authentification et TLS si nécessaire. Configurer `RATELIMIT_STORAGE_URI` hors Git. Ce backend n'est ni installé ni testé dans cette tâche.
- `RATELIMIT_SWALLOW_ERRORS=False` et `RATELIMIT_IN_MEMORY_FALLBACK_ENABLED=False` : ne pas ignorer une panne de stockage et ne pas basculer vers des compteurs locaux indépendants. Une panne peut rendre la route indisponible ; aucun succès d'authentification ne doit en résulter. Tester les pannes du backend avant déploiement.
- Une fenêtre fixe peut autoriser un burst à la frontière de deux fenêtres. Ces quotas ne sont pas des verrouillages permanents de compte et n'empêchent pas toutes les attaques distribuées ou le déni de service. Un quota par email peut être utilisé pour gêner temporairement un compte connu. Les protections Argon2id, MFA et anti-rejeu restent indépendantes.
- Aucune garantie de confidentialité des identifiants dans le backend de limitation : protéger ses accès, sa rétention et ses logs. Ne jamais journaliser les corps des requêtes.

## Validation

Depuis `web/` :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_rate_limit_policy.py -v
.\.venv\Scripts\python.exe -m pytest tests -q
```

Huit nouveaux tests : quotas MFA partagés IP et compte, nouvelle session sans remise à zéro, cookie révoqué, séparation des comptes, GET, réponse 429 et déconnexion, séparation connexion/MFA, configuration explicite. Les tests existants couvrent aussi l'inscription, la normalisation email, les requêtes multi-IP et l'en-tête de proxy falsifié. Total attendu si les 235 tests précédents sont présents : 243. La configuration seule ne constitue pas un test de panne réelle du stockage.

## Références techniques

- https://flask-limiter.readthedocs.io/en/stable/api.html
- https://flask-limiter.readthedocs.io/en/stable/configuration.html
