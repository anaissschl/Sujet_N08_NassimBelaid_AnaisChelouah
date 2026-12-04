# Recette fonctionnelle et de sécurité — Authentification / MFA

> Document du lot auth/MFA conservé comme historique des tâches. Les nombres de tests intermédiaires et les travaux alors « à réaliser » décrivent la phase d’origine ; les références actuelles sont [Contrats](../CONTRATS_WEB.md), [Sécurité](../SECURITE_WEB.md), [Tests](../TESTS_WEB.md) et [Journal](../JOURNAL_INTEGRATION_WEB.md).

## 1. Périmètre

Branche `feat/auth-mfa`, étape 3 du mini-projet SécuLog, sujet 08.
L'énoncé demande notamment l'inscription, l'authentification par mot de passe
et second facteur et le contrôle des accès selon les rôles. Les modules
évaluation, administration et l'intégration IA ne sont pas validés par cette recette.

Cette suite complète les tests unitaires et fonctionnels déjà présents. Elle
n'introduit aucune nouvelle dépendance ni modification du code de production.
Le total de référence est de 243 cas attendus avant cette tâche, à confirmer
par une collecte pytest sur le dépôt local. Ne pas présenter un nombre attendu
comme un résultat exécuté.

## 2. Méthode

`web/tests/test_auth_integration.py` utilise la factory Flask réelle, des clients
HTTP ordinaires, la protection CSRF, le contrôle de session Flask-Login fort,
les quotas actifs et une base SQLite sur disque dans `tmp_path`. Aucun compte
réel, aucune base de développement et aucune identité simulée. Les clés et
mots de passe sont synthétiques. L'horloge du service de session et du MFA
est contrôlée pour éviter une dépendance au changement réel de période TOTP.
Les requêtes HTTPS sont simulées par le client Flask et non par un serveur TLS.
Les POST légitimes fournissent explicitement un Referer de même origine.

## 3. Neuf nouveaux cas automatisés

| Cas | Attendu |
| --- | --- |
| Parcours public complet : inscription, premier facteur, QR, activation, profil, logout, nouvelle connexion | Pas d'accès avant MFA, rôle USER malgré les champs injectés, rejet du même pas TOTP, nouveau jeton, révocation persistante |
| Cookie signé altéré | Profil refusé ; session originale inchangée |
| CSRF d'un autre navigateur | HTTP 400 ; session toujours utilisable |
| Cookie authentifié HTTPS et en-têtes | Secure, HttpOnly, SameSite=Lax, expiration, HSTS, CSP, no-store |
| Formulaire d'inscription trop volumineux | HTTP 413, aucune création de compte/session |
| Formulaire de connexion trop volumineux | HTTP 413, aucune création de compte/session |
| Nouvelle instance de l'application après logout | Ancien cookie refusé, révocation conservée en SQLite |
| Échec du premier facteur | HTTP 401, pas de mot de passe reflété dans la réponse ni dans les journaux capturés, aucune session |
| Referer HTTPS d'origine étrangère malgré CSRF valide | HTTP 400, aucune écriture utilisateur/session |

Ces vérifications sont complémentaires : elles ne prouvent pas l'absence de toute
vulnérabilité et ne constituent pas un audit de déploiement complet.

## 4. Exécution (PowerShell)

Depuis la racine du dépôt :

```powershell
cd web
.\.venv\Scripts\python.exe -m pytest tests/test_auth_integration.py -v
.\.venv\Scripts\python.exe -m pytest tests --collect-only -q
.\.venv\Scripts\python.exe -m pytest tests -q
```

Attendus : 9 nouveaux cas ; 252 au total si les 243 précédents sont présents.
Noter le résultat réellement affiché, y compris avertissements et échecs.
Les tests ont été préparés et leur syntaxe vérifiée ; exécution Flask à confirmer
sur l'environnement du projet.

## 5. Recette manuelle (compte synthétique uniquement)

| ID | Action | Attendu |
| --- | --- | --- |
| M01 | Créer un compte neuf et essayer de consulter `/auth/profile` | Redirection vers la connexion |
| M02 | Connexion avec mauvais mot de passe puis bon mot de passe | Refus puis configuration MFA, profil toujours inaccessible |
| M03 | Générer le QR, saisir un code incorrect puis un code valide | Refus puis activation et accès au profil |
| M04 | Vérifier identité, rôle, dates et absence de secrets sur le profil | Informations correctes, aucune donnée d'authentification sensible |
| M05 | Se déconnecter puis utiliser le bouton Retour et actualiser | Aucun nouvel accès au profil sans connexion |
| M06 | Nouvelle connexion, MFA sans QR, ancien pas refusé si encore courant puis nouveau pas accepté | Authentification complète uniquement avec pas non consommé |
| M07 | Deux navigateurs, même compte et même code au même instant | Au plus une authentification pour le pas |
| M08 | Dépasser le quota, puis annuler le MFA | HTTP 429, déconnexion possible avec CSRF valide |

Respecter les quotas : les POST de génération et d'activation consomment aussi
le quota MFA. Réinitialiser l'environnement de test ou attendre une nouvelle
fenêtre si nécessaire. Ne pas utiliser de comptes ou secrets personnels.

## 6. Points ouverts avant fusion et déploiement

- RBAC réel : accès à `/admin/` interdit à USER et visiteurs ; ADMIN seul autorisé ;
  modification d'un ADMIN interdite ; routes privées inaccessibles avant MFA.
- Désactivation administrative : `revoke_user_sessions(user_id)` dans la même
  transaction ; réactivation ne ressuscitant aucune ancienne session. Vérifier
  également la concurrence entre désactivation et authentification.
- Évaluation : ne conserver ni le mot de passe évalué ni son hash ou ses
  caractéristiques dans la base, les cookies, les journaux, les URL et le
  stockage navigateur ; CSRF, accès et réponses no-store à tester après fusion.
- IA : tests d'intégration du modèle fourni en étape 4, sans réentraînement et
  sans zxcvbn en production.
- HTTPS réel : le conflit du référent identifié lors du lot auth est traité par le correctif 3.3.5 (no-referrer en HTTP, same-origin en HTTPS, CSRF strict inchangé). Les tests Flask fournissent le Referer explicitement ; ils ne prouvent pas l'interaction réelle navigateur/TLS. Le développement reste HTTP sur boucle locale et la recette navigateur HTTPS est reportée au déploiement.
- Quotas en mémoire : non partagés entre processus, réinitialisés au redémarrage.
  Tester un stockage partagé si déploiement multi-processus.
- Les tests de journaux concernent les journaux Python capturés par pytest ;
  ils ne couvrent pas les journaux d'un proxy, serveur externe ou APM.

## 7. Critères de clôture

- Les 9 nouveaux cas et la suite complète passent sur la branche locale.
- Les scénarios manuels essentiels sont validés et leurs résultats consignés.
- Les points ouverts ci-dessus sont documentés pour la fusion / étape 4.
- Le fichier `docs/TESTS_WEB.md` indique le total réellement exécuté.
- Les tests et cette recette sont commités sur `feat/auth-mfa`.
