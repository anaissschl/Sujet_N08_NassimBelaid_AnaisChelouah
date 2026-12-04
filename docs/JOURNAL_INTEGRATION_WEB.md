# SécuLog — Journal d’intégration web

## 1. Objectif du document

Ce journal permet aux deux membres du binôme de suivre les modifications réalisées pendant l'intégration de l'étape 03. Il explique, pour chaque commit, les fichiers concernés, ce qui a changé, pourquoi cela était nécessaire et les garanties de sécurité conservées. Il doit être complété au fil des phases, sans effacer l'historique des décisions.

Périmètre : intégration des lots `feat/auth-mfa` (inscription, connexion, MFA, sessions, profil, déconnexion) et `feat/evaluation-rbac` (évaluation simulée, permissions, administration, confidentialité).

Base de travail : `feat/web-foundation`, commit de fusion `195b278`. Branche de corrections prévue : `feat/web-integration` (à confirmer avec `git branch --show-current`). Les identifiants des nouveaux commits sont à renseigner après leur création ; les intitulés ci-dessous sont ceux proposés pour les corrections.

Aucun changement dans `ai/` durant les phases de correction 3.3.2 à 3.3.6. L'intégration du véritable Random Forest reste réservée à l'étape 04.

## 2. État initial après fusion

| Commit | Description |
|---|---|
| `499755a` | Dernier commit auth/MFA communiqué : tests d'intégration et de sécurité. |
| `3cee012` | Documentation du lot évaluation, RBAC, administration et confidentialité. |
| `b6bcf55` | Fusion du lot évaluation/RBAC dans `feat/web-foundation`. |
| `195b278` | Fusion du lot auth/MFA dans `feat/web-foundation`, sans conflit Git signalé. |

Les 463 tests initiaux ont été collectés : **415 réussis, 48 échoués** (72,21 s). Les deux lots étaient présents, mais une partie des tests du lot évaluation/RBAC reposait encore sur le comportement de l'application avant l'arrivée de l'authentification réelle.

Les échecs se répartissaient en 42 différences de comportement HTTP (302 au lieu de 401) et 6 autres échecs : deux sur les imports du service de sessions, un sur le nombre de requêtes SQL, un sur les scripts locaux, un sur le schéma de la base et un sur le CSRF dans la navigation.

### Suivi des phases

| Phase | État | Résultats / remarques |
|---|---|---|
| 3.3.1 — Audit du code fusionné | Terminé | Analyse statique ; aucun fichier applicatif modifié. |
| 3.3.2 — Harmonisation RBAC et authentification | Validée sur la suite attendue | 463 réussis, 6 échecs résiduels prévus, 469 collectés (70,85 s). |
| 3.3.3 — Adaptation des six autres tests | Validée | Les six tests corrigés ont réussi, selon le retour local ; suite de référence de 469 cas. |
| 3.3.4 — Révocation administrative et concurrence | Validée par les tests automatisés | 477 réussis, aucun échec, selon le retour local. Migration de la base de développement et essais manuels à confirmer séparément. |
| 3.3.5 — HTTP local, HTTPS futur et CSRF | Validée par les tests automatisés | 483 réussis, aucun échec, selon le retour local. |
| 3.3.6 — Validation fonctionnelle complète | Validée par les tests automatisés | Tous les tests réussis selon le retour utilisateur (suite attendue de 498 cas). |
| 3.3.7 — Harmonisation des interfaces | Validée | 504 tests réussis et recette graphique réelle confirmée le 4 décembre 2026. |
| 3.3.8 — Documentation et finalisation | Correctif documentaire préparé | Aucun changement de code ; commit et fusion à confirmer. |

## 3. Phase 3.3.1 — Audit du code fusionné

**Commit :** aucun commit applicatif nécessaire (audit sans modification).

L'audit de l'archive `SecuLog-integration.zip` a permis de repérer les incompatibilités entre les deux lots et de définir les phases de correction. Le contrat `revoke_user_sessions(user_id)` du lot auth/MFA est compatible avec l'appel prévu par le module administratif : même transaction `db.session`, commit sous la responsabilité du service administratif.

Points à vérifier ultérieurement : création tardive d'une session partielle lors d'une désactivation concurrente, révocation durable après réactivation, HTTPS/CSRF, cohérence de la navigation et confidentialité des mots de passe évalués. L'audit ne constitue pas une preuve d'exécution ni une garantie de sécurité exhaustive.

## 4. Phase 3.3.2 — Harmonisation RBAC et authentification

**Commit proposé :** `fix(rbac): harmonize authentication and access control`  
**SHA :** à renseigner depuis Git.  
**Correctif :** `seculog-phase-3.3.2-rbac.patch` (ou ZIP équivalent).  
**Périmètre :** 11 fichiers modifiés, dont 3 fichiers applicatifs, 7 fichiers de tests et 1 document. Six cas de test supplémentaires.

### 4.1. Pourquoi cette correction ?

Avant la fusion, les décorateurs RBAC déléguaient les refus d'identité à Flask-Login, qui répondait par 401. Le lot auth/MFA configure une page de connexion, ce qui déclenchait désormais une redirection 302, y compris pour des POST. Le comportement par défaut pouvait également inclure la destination demandée dans `next` et ajouter un message flash dans la session.

Il fallait harmoniser les réponses HTTP sans supprimer les décorateurs du binôme, sans affaiblir le contrôle MFA et sans recopier de paramètres potentiellement sensibles dans une redirection.

### 4.2. Contrat commun retenu

| État | GET / HEAD privé | POST privé avec CSRF valide |
|---|---|---|
| Identité anonyme, expirée, révoquée ou rejetée | 302 vers `/auth/login` uniquement | 401 |
| Marqueur MFA partiel encore présent | 401 | 401 |
| USER sur une route réservée ADMIN | 403 | 403 |
| Rôle inconnu | 403 | 403 |
| Identité complète et autorisée | Traitement normal | Traitement normal |

Une identité incohérente (marqueurs partiels et identité complète) peut être nettoyée avant le RBAC et suivre ensuite la règle anonyme. Une session partielle expirée dont les marqueurs restent présents est refusée en 401 jusqu'au nettoyage par le parcours de connexion. Les protections CSRF, taille et quota peuvent intercepter une requête avant le RBAC (400, 413 ou 429 notamment).

### 4.3. Détail des fichiers applicatifs

#### `web/app/modules/auth/__init__.py`

- **Modification :** ajout de `authentication_required_response()` et enregistrement via `login_manager.unauthorized_handler()` dans `configure_login_view()`. GET/HEAD redirige vers `url_for('auth.login')`, les autres méthodes reçoivent 401.
- **Pourquoi :** centraliser le comportement des refus et conserver les appels existants à `login_manager.unauthorized()` dans les décorateurs RBAC.
- **Garantie :** aucun paramètre `next` recopié, aucun flash ajouté par ce gestionnaire, aucun traitement de la vue privée refusée. Cela ne garantit pas qu'une valeur volontairement placée dans un GET soit absente des journaux d'accès du serveur ou d'un proxy.

#### `web/app/security/permissions.py`

- **Modification :** import de `PENDING_KEYS` depuis `auth_sessions.py`, remplacement du contrôle des deux anciens marqueurs par `any(key in session for key in PENDING_KEYS)`. La documentation du décorateur décrit le nouveau comportement de Flask-Login.
- **Pourquoi :** partager la même définition d'une authentification partielle : `pending_user_id`, `pending_auth_at`, `pending_session_token`.
- **Garantie :** un seul marqueur suffit au refus ; les fonctions `_authentication_failure()`, `authenticated_required`, `admin_required` et `navigation_permissions()` et leurs contrôles de rôle et d'activité sont conservés.

#### `web/app/modules/auth/routes.py`

- **Modification :** le profil utilise `@authenticated_required` à la place de `@login_required` ; adaptation des imports.
- **Pourquoi :** appliquer la même politique RBAC au profil, à l'évaluation et à l'administration.
- **Garantie :** la vérification supplémentaire de la session serveur dans `profile()` est conservée, ainsi que l'identité issue de `current_user`. Aucun changement au service d'inscription, de connexion ou de déconnexion dans ce correctif.

### 4.4. Détail des fichiers de tests

| Fichier (dans `web/tests/`) | Modification | Pourquoi et garantie conservée |
|---|---|---|
| `test_admin.py` | Adaptation des refus GET à 302 pour les identités anonymes, désactivées ou nettoyées ; contrôle exact de `Location`. | Préserver le refus d'accès à l'administration, l'absence de contenu administratif et `no-store`. Le refus USER en 403 demeure. |
| `test_admin_status.py` | Distingue le GET de confirmation (302 pour les identités rejetées) du POST de mutation (401). | Vérifie que l'accès direct est refusé et qu'aucun changement de statut ni appel de révocation n'a lieu en cas de refus. |
| `test_auth_integration.py` | `assert_private_denied()` distingue état anonyme et session partielle réelle ; contrôle des accès à l'évaluation et à l'administration pendant l'enrôlement. | Vérifier la vraie connexion avec MFA : aucune page privée accessible avant validation du second facteur. Contrôle également l'absence de redirection lors du refus MFA. |
| `test_evaluation_routes.py` | GET refusé avec redirection exacte, même en présence d'un paramètre synthétique dans l'URL ; POST refusé en 401 sans `Location`. | Ne pas transmettre les marqueurs sensibles dans la réponse ou la redirection et ne jamais appeler le service d'évaluation en cas de refus. |
| `test_navigation.py` | Adapte les attentes 302/401 aux états réels de session et vérifie la destination des redirections. | Les liens protégés restent absents pour une identité refusée ; la saisie directe d'une URL ne contourne pas le contrôle. |
| `test_profile.py` | Une session partielle réelle reçoit 401 sans `Location` sur le profil. | L'accès au profil reste interdit tant que le MFA n'est pas terminé. Le parcours de vérification MFA reste accessible. |
| `test_rbac.py` | Ajout d'un helper `assert_login_redirect()` ; cas du jeton MFA isolé ; test de confidentialité de la redirection avec paramètres synthétiques ; vérifications de l'absence de `Location` pour les POST refusés. | Conserver le refus des identités non autorisées, la non-exécution des vues protégées, les contrôles de rôle et l'absence de flash ou de destination externe lors des refus testés. |

L'augmentation de six cas provient notamment de la paramétrisation du nouveau marqueur MFA et du test de redirection. Aucun test n'a été désactivé dans ce correctif.

### 4.5. Documentation

#### `docs/CONTRATS_WEB.md`

- **Modification :** remplace l'ancienne règle générale de refus par la politique GET/HEAD, POST, MFA partielle et rôles décrite ci-dessus.
- **Pourquoi :** éviter que les deux lots interprètent différemment les mêmes états d'authentification.
- **À compléter :** le reste du document sera synchronisé lors de la finalisation (notamment les garanties de révocation administrative réelle).

### 4.6. Résultat de validation

Commande lancée depuis `web/` :

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

Résultat communiqué après application :

```text
6 failed, 463 passed in 70.85s (0:01:10)
```

Les 42 échecs liés à l'ancien comportement HTTP sont résolus ; six échecs résiduels attendus sont à traiter dans la phase suivante. Il ne s'agit pas encore d'une validation complète de l'application fusionnée. Les essais manuels et HTTPS réels ne sont pas attestés par ce résultat.

## 5. Phase 3.3.3 — Adaptation des six autres tests

**Commit proposé :** `test(web): adapt remaining tests to integrated authentication`  
**SHA :** à renseigner depuis Git.  
**Correctif :** `seculog-phase-3.3.3-tests.patch` (ou ZIP équivalent).  
**Périmètre :** quatre fichiers de tests modifiés ; aucun changement du code de production, des modèles ou des templates ; aucun nouveau cas ajouté, aucun test supprimé.

### 5.1. Pourquoi cette correction ?

Les six échecs restants concernent des hypothèses valables avant la fusion : absence du service de sessions, présence d'une seule table, absence du formulaire de déconnexion, nombre de requêtes et scripts chargés. Il faut actualiser ces hypothèses sans supprimer les contrôles de sécurité initiaux.

### 5.2. `web/tests/test_admin.py` — deux corrections

**`test_admin_get_selects_only_public_listing_fields`**

- **Modification :** quatre SELECT attendus et classés : lecture de session serveur, lecture de l'identité ADMIN, deux lectures de consultation (statistiques et projection des comptes USER). Le test vérifie les prédicats du contrôle de session, dont le jeton haché, le propriétaire, la non-révocation, l'activité et le MFA.
- **Pourquoi :** le nouveau chargeur d'identité effectue une lecture SQL supplémentaire afin de vérifier la session serveur. Une simple attente de trois requêtes n'est plus valide.
- **Garantie :** les deux requêtes de consultation restent filtrées sur USER et excluent `password_hash`, `mfa_secret_encrypted`, `mfa_last_used_step` et `token_hash`. Les assertions HTML existantes sont préservées.

**`test_admin_page_keeps_security_headers_and_uses_local_assets`**

- **Modification :** attend maintenant `main.js` et `admin.js` dans les scripts ; vérifie que le second est accessible en HTTP 200.
- **Pourquoi :** le service de révocation existe après fusion ; l'interface d'administration charge donc le script local lié aux actions de changement de statut.
- **Garantie :** les ressources restent locales ; les contrôles CSP, absence de scripts/styles inline et d'attributs événementiels inline sont conservés.

### 5.3. `web/tests/test_admin_status.py` — deux corrections

**`test_absent_sessions_module_blocks_mutations`** et **`test_internal_import_error_is_not_treated_as_missing_module`**.

- **Modification :** suppression de l'usage de `sys.modules` pour rendre globalement indisponible `auth_sessions`. Ajout de `simulate_admin_revoker_import_failure()` : l'interception de l'import cible uniquement `revoke_user_sessions` demandé depuis le dictionnaire de globals du module administratif, avec le chemin relatif correspondant. Deux erreurs synthétiques distinctes sont conservées. Le premier test vérifie explicitement que la liste administrative reste accessible en 200.
- **Pourquoi :** Flask-Login et MFA dépendent aussi du module `auth_sessions`. Une panne simulée à l'échelle de l'application empêche l'authentification avant d'atteindre le code administratif que l'on cherche à tester.
- **Garantie :** le vrai garde d'import du service administratif reste exercé ; indisponibilité du module = 503, erreur de dépendance interne = 500 générique ; les assertions d'absence de mutation restent en place. Ce test simule une panne du raccordement administratif, pas la disparition globale du module de sessions, qui est désormais une dépendance essentielle.

### 5.4. `web/tests/test_evaluation_privacy.py` — une correction

**`test_evaluations_leave_database_sessions_and_files_unchanged`**.

- **Modification :** l'ensemble des tables attendu devient `{'users', 'auth_sessions'}` au lieu de `['users']`.
- **Pourquoi :** notre modèle de sessions persistantes ajoute légitimement la table `auth_sessions`.
- **Garantie :** la comparaison du dump SQLite complet avant/après les trois évaluations est conservée, ainsi que la surveillance SQL (lectures uniquement), la comparaison du cookie, l'absence de fichiers résiduels et les contrôles de fuite de la saisie dans les réponses, sessions et journaux capturés. La présence de la nouvelle table ne permet aucune persistance des mots de passe évalués.

### 5.5. `web/tests/test_navigation.py` — une correction

**`test_navigation_uses_local_resources_and_keeps_security_headers`**.

- **Modification :** le parseur HTML `PageNavigation` recense les formulaires et champs CSRF dans `nav`. Le test exige exactement un formulaire POST vers `/auth/logout`, contenant un unique champ CSRF caché. Le jeton rendu est validé par `validate_csrf()` dans un contexte de requête utilisant la graine de la session du client de test. Le test vérifie aussi que la graine brute et le jeton de session authentifiée ne figurent pas dans le HTML.
- **Pourquoi :** le formulaire de déconnexion a besoin d'un jeton CSRF. L'ancienne interdiction globale du nom `csrf_token` dans la navigation est incompatible avec une déconnexion POST protégée.
- **Garantie :** seul le champ CSRF légitime est autorisé dans ce formulaire ; les contrôles d'absence de secrets MFA, hashes et marqueurs d'identité restent présents et sont renforcés. Les en-têtes de sécurité sont toujours vérifiés.

### 5.6. Résultat de validation

**Validation locale confirmée le 4 décembre 2026 : les six tests corrigés ont réussi.** Le total attendu à ce stade était :

```text
469 passed
```

Commandes depuis `web/` :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_admin.py tests/test_admin_status.py tests/test_evaluation_privacy.py tests/test_navigation.py -q
.\.venv\Scripts\python.exe -m pytest tests -q
```

- Résultat réel : les six tests précédemment en échec sont validés par le retour utilisateur ; la suite complète ultérieure (3.3.4) confirme 477 tests réussis, dont les 469 cas précédents.
- Durée et sortie complète propre à la phase 3.3.3 : non communiquées.
- Aucun échec résiduel signalé.

La politique `Referrer-Policy: no-referrer` n'a pas été modifiée pendant ces deux phases. Sa correction est prévue en 3.3.5. Les deux correctifs ont été préparés et contrôlés statiquement ; le journal ne revendique pas une exécution indépendante de Flask/Pytest sur l'environnement de préparation.

## 6. Décisions communes et points encore ouverts

| Sujet | Décision / état |
|---|---|
| Architecture RBAC | Conserver les décorateurs et la navigation du lot évaluation/RBAC ; les alimenter avec l'identité auth/MFA réelle. |
| Authentification | MFA obligatoire avant accès privé ; sessions serveur hachées, expirables et révocables. |
| Révocation administrative | Même transaction que le changement de statut ; compteur `auth_epoch` et garde SQL de création PENDING ajoutés en 3.3.4. Tests HTTP de concurrence validés dans la suite locale de 477 cas. |
| HTTPS et CSRF | Proposer `Referrer-Policy: same-origin` et conserver `WTF_CSRF_SSL_STRICT` ; tests réels à réaliser. |
| Confidentialité | Aucun stockage, hachage pour stockage, journal applicatif ou réaffichage de la valeur évaluée. Les limites navigateur/proxy restent à examiner. |
| IA | Conserver le simulateur pour l'étape 03 ; ne pas modifier le modèle, ni intégrer zxcvbn en production. |

## 7. Modèle à compléter pour chaque prochain commit

Copier ce modèle à la suite des entrées existantes pour les phases 3.3.5 et suivantes (ou pour un commit supplémentaire de correction). Mettre aussi à jour le tableau de suivi en début de document.

```markdown
## Phase X — Intitulé

**Commit :** `type(scope): description`
**SHA :** à renseigner
**État :** préparé / appliqué / validé
**Périmètre :** fichiers concernés

### Pourquoi ce commit ?
Problème constaté, contexte et objectif.

### Détail des fichiers

#### `chemin/du/fichier.py` — créé / modifié / supprimé
- Avant : comportement initial.
- Modification : fonctions, règles ou assertions effectivement changées.
- Pourquoi : raison technique ou métier.
- Impact : autres modules concernés, compatibilité et garanties de sécurité.

(Répéter pour chaque fichier.)

### Décisions et limites
Choix effectués, points à discuter avec le binôme et risques restant à vérifier.

### Validation
- Commandes exécutées : …
- Résultat réel : … réussis, … échoués, … ignorés.
- Tests manuels effectués : …
- Vérifications restantes : …
```

Pour retrouver les références réelles et les fichiers d'un commit :

```powershell
git log --oneline -10
git show --stat <SHA>
git show <SHA> -- <chemin-du-fichier>
```

## 8. Sources de ce journal

- Archive du projet fusionné `SecuLog-integration.zip`, base communiquée `195b278`.
- Diffs complets `seculog-phase-3.3.2-rbac.patch` et `seculog-phase-3.3.3-tests.patch` : inventaire et explications des modifications.
- Sorties Git et Pytest communiquées par le binôme en charge de l'intégration.
- Contrats et documents du lot évaluation/RBAC dans `docs/evaluation-rbac/`.

Les SHA des commits de correction ne sont pas encore communiqués. Les résultats de validation locale des phases 3.3.3 et 3.3.4 ont été confirmés par le retour utilisateur du 4 décembre 2026.


## 9. Phase 3.3.4 — Révocation administrative et concurrence

**Commit proposé :** `fix(security): secure administrative session revocation`
**SHA :** à renseigner après commit.
**État :** validée par la suite automatisée locale (477 tests réussis).
**Base :** archive 195b278 + correctifs 3.3.2 et 3.3.3 + journal précédent.
**Périmètre :** 11 fichiers (7 applicatifs dont une migration, 1 fichier de tests et 3 documents).

### 9.1. Pourquoi ce commit ?

Le service du lot administration appelait déjà `revoke_user_sessions(user_id)` avant son commit et révoquait les jetons existants. Cependant, une requête de connexion pouvait vérifier le mot de passe lorsque le compte était actif, puis créer une session PENDING après la désactivation. Une simple relecture du statut ne suffit pas si le compte a entre-temps été réactivé. La solution retenue est une version monotone du statut (`auth_epoch`) et un UPDATE conditionnel qui valide la preuve du premier facteur avant toute création de session, dans la même transaction d'écriture SQLite. Aucun changement du RBAC ou de la politique HTTP 3.3.2.

### 9.2. Fichiers applicatifs

#### `web/app/models/user.py` — modifié
- Ajout de `auth_epoch`, entier non nul, défaut 0, avec contrainte SQLite vérifiant le type entier et la valeur non négative.
- Pourquoi : distinguer un compte actif en version 0 du même compte actif en version 2 après désactivation/réactivation. Ce compteur est interne ; il ne contient aucun secret.
- Impact : migration de la table `users` obligatoire ; pas de nouvelle table. Le rôle, le mot de passe et le secret MFA ne changent pas.

#### `web/app/modules/admin/services.py` — modifié
- L'UPDATE conditionnel existant incrémente `auth_epoch` dans le même statement que `is_active`. Une répétition sans changement reste sans écriture persistante.
- Pourquoi : invalider aussi les preuves du premier facteur en cours, même après réactivation.
- Impact : la logique du binôme, la protection des comptes ADMIN, la résolution du service, la révocation lors de la désactivation et le commit unique sont conservés. En cas d'exception, statut, version et révocation sont annulés ensemble.

#### `web/app/modules/auth/login_service.py` — modifié
- `authenticate_password()` sélectionne les valeurs scalaires nécessaires et termine la lecture avant Argon2id. Il retourne `VerifiedPassword` (instantané interne immuable, sans repr détaillée) plutôt qu'un objet ORM. Le rehash éventuel est calculé mais pas encore écrit.
- Pourquoi : éviter de tenir le verrou d'écriture pendant le calcul Argon2id ; conserver la version et le hash réellement vérifiés, même après rollback de la lecture.
- Impact : normalisation, hash fictif pour les comptes absents, validation Argon2id et politique de rehash conservés. Les hashes de la preuve ne sont pas envoyés au navigateur ni journalisés.

#### `web/app/security/auth_sessions.py` — modifié
- `start_pending_auth()` reçoit l'instantané sous forme d'arguments nommés. Le premier UPDATE compare ID, activité, version et hash, applique le rehash si nécessaire et retourne l'état MFA courant. Si aucune ligne ne correspond, `PendingAuthRejected` ; sinon révocation du précédent jeton partiel, création PENDING et commit dans la même transaction. Cookie renouvelé après commit seulement.
- Pourquoi : acquérir le verrou d'écriture SQLite avant la création de session et empêcher l'insertion tardive après un changement de statut. Le statut MFA utilisé pour la redirection provient de cette transaction.
- Impact : `revoke_user_sessions()` conserve sa signature et l'absence de commit ; les fonctions de vérification des sessions et le service MFA existant ne sont pas réécrits. Une connexion concurrente au rehash peut devoir recommencer si le hash a changé.

#### `web/app/modules/auth/routes.py` — modifié
- Adapte l'appel au nouveau contrat interne de `authenticate_password()` et `start_pending_auth()`. En cas de preuve obsolète, rollback et même message générique 401 que pour de mauvais identifiants.
- Pourquoi : ne pas révéler un changement de statut ni autoriser une session avec une preuve périmée. Les redirections internes setup/verify et les quotas ne changent pas.

#### `web/app/security/session_schema.py` — créé
- Migration SQLite ciblée `upgrade_auth_epoch()`. Si la colonne est absente, ALTER TABLE puis révocation des sessions héritées non révoquées, dans une transaction explicite. La colonne existante rend l'opération sans effet.
- Pourquoi : `create_all()` seul ne modifie pas une table existante. Les sessions antérieures à la correction sont invalidées par prudence, sans perte de comptes ou de secrets MFA.
- Impact : arrêter le serveur et sauvegarder la base avant migration ; les utilisateurs devront se reconnecter une seule fois. Pas de nouvelle dépendance. Ne pas traiter la sauvegarde comme un fichier à versionner.

#### `web/app/__init__.py` — modifié
- `init-db` appelle la migration après `db.create_all()` et affiche un message si une mise à niveau a été effectuée.
- Pourquoi : fournir une commande unique pour les installations neuves et existantes ; ne pas migrer automatiquement pendant une requête HTTP.

### 9.3. Tests

#### `web/tests/test_admin_session_integration.py` — créé
- 8 cas sur une base SQLite fichier temporaire, avec clients Flask ordinaires, formulaires CSRF, mot de passe et TOTP réels. Comptes synthétiques préparés en base, sans simuler leur authentification. Horloge TOTP contrôlée, synchronisation de deux requêtes par événements ; aucune écriture SQL de concurrence simulée.
- Deux sessions complètes et une partielle révoquées par le vrai POST admin ; rejet des anciens cookies après réactivation et nouvelle connexion possible.
- Répétition du même statut : aucune augmentation de version ni révocation supplémentaire.
- Connexion suspendue après Argon2id, avant création de session, avec désactivation seule ou désactivation puis réactivation (2 cas).
- Session PENDING commitée avant désactivation/réactivation mais cookie remis après : jeton durablement refusé.
- Vérification TOTP suspendue avant consommation du premier facteur, puis désactivation/réactivation : aucune session complète utilisable.
- Erreur injectée après le vrai service de révocation : rollback du statut, du compteur et des jetons.
- Migration d'un schéma antérieur : préservation du hash, invalidation des anciennes sessions et idempotence au second `init-db`.

### 9.4. Documents

- `docs/DATABASE_WEB.md` : colonne, tables, contrôle d'identité et procédure de migration ; remplacement des informations obsolètes du socle concernant le schéma et le chargeur.
- `docs/CONTRATS_WEB.md` : contrat de preuve du premier facteur, version du statut, transaction, refus générique et migration obligatoire.
- `docs/JOURNAL_INTEGRATION_WEB.md` : présente entrée, état d'avancement et raisons des modifications.

### 9.5. Validation et limites

- Vérifié dans l'environnement de préparation : compilation Python, et essai isolé SQLite/SQLAlchemy de l'ALTER TABLE, de la contrainte et de l'UPDATE RETURNING (y compris MFA faux et refus d'une version ancienne). Les tests Flask ne sont pas exécutables ici faute de dépendances ; aucune validation HTTP ou de concurrence ne doit être déclarée réussie avant exécution locale.
- Commandes de validation depuis `web/` : `.\.venv\Scripts\python.exe -m pytest tests/test_admin_session_integration.py -v` (8 cas), puis `.\.venv\Scripts\python.exe -m pytest tests -q` (477 cas).
- **Résultat réel communiqué le 4 décembre 2026 : 477 tests réussis, aucun échec.** Les huit nouveaux cas sont donc validés dans la suite complète, ainsi que les 469 cas précédents. Durée et SHA non communiqués.
- La réussite du test de migration sur base temporaire ne confirme pas à elle seule la migration effective de la base locale de développement. Les essais manuels multi-navigateurs et la répétition des tests de concurrence ne sont pas attestés par le retour utilisateur.
- Limites : pas d'annulation d'une opération HTTP déjà autorisée avant désactivation ; la révocation s'applique aux requêtes suivantes et aux nouvelles créations de sessions. Les changements de statut doivent passer par le service administratif. Une panne ou contention SQLite peut produire un refus générique 500, sans session nouvellement créée. Pas de garantie sur d'autres moteurs SQL. Pas de modification du modèle IA ni de la politique HTTPS/CSRF (phase suivante).

## 10. Phase 3.3.5 révisée — HTTP local, HTTPS futur et CSRF

**Commit proposé :** `fix(security): separate local HTTP and deployment HTTPS`

**État :** correctif préparé, à valider localement. Base : 477 tests réussis (3.3.4). Le premier correctif 3.3.5 a été annulé par le binôme en charge de l'intégration après un avertissement Firefox dû au certificat autosigné. Cette version le remplace, elle ne s'applique pas par-dessus.

### 10.1. Décision et justification

Aucun certificat local n'est nécessaire pour le développement universitaire. Le lancement doit être limité à HTTP 127.0.0.1 ; TLS est réservé au futur déploiement. Le jeton CSRF reste obligatoire dans les deux modes. La politique du référent dépend du schéma reconnu par Flask : no-referrer en HTTP (comportement historique), same-origin en HTTPS (compatible avec le contrôle strict Flask-WTF). Le changement ne concerne ni l'IA, ni les rôles, ni la base, ni les services de sessions. En HTTPS futur, Secure doit être activé par la configuration de déploiement ; TLS et le frontal ne sont pas installés dans cette phase.

### 10.2. Fichiers applicatifs

- `web/run_local.py` (créé) : lanceur HTTP sur 127.0.0.1, port 5001 modifiable, pas de débogueur ni de rechargement. Définit les variables du processus local (cookie non Secure, profil development, quotas mémoire, simulation explicitement demandée avec --scenario). Pourquoi : éviter les certificats autosignés et les manipulations répétées de .env, sans écraser les secrets ou modifier le point d'entrée de déploiement `run.py`.
- `web/app/config.py` : rend `WTF_CSRF_SSL_STRICT=True` explicite, conserve `WTF_CSRF_ENABLED=True` et le défaut Secure. Pourquoi : aucun relâchement du contrôle des formulaires HTTPS.
- `web/app/security/headers.py` : choix du Referrer-Policy selon `request.is_secure` ; conserve CSP, no-store et HSTS uniquement HTTPS. Pourquoi : résoudre l'incompatibilité du référent en HTTPS sans changer la politique HTTP locale.
- `web/.env.example` : exemple explicitement destiné au développement avec simulation désactivée par défaut. Le vrai .env n'est pas modifié. Pourquoi : distinguer les réglages locaux de ceux du futur déploiement.

### 10.3. Tests

- `web/tests/test_admin.py`, `web/tests/test_navigation.py`, `web/tests/test_auth_integration.py` : leurs requêtes HTTPS attendent maintenant same-origin ; toutes les autres assertions restent intactes. Les tests HTTP de confidentialité continuent d'exiger no-referrer.
- `web/tests/test_local_csrf_integration.py` (créé) : deux parcours USER et ADMIN paramétrés en HTTP local et HTTPS simulé (4 cas). Pour chaque formulaire : rejet du jeton absent, invalide ou d'une autre session ; en HTTPS, rejet supplémentaire des référents absents ou d'une autre origine (domaine, port, schéma). Soumissions légitimes, cookies, en-têtes et instantanés de la base vérifiés. Aucun service TLS ou compte réel.
- `web/tests/test_run_local.py` (créé) : 2 cas vérifient la configuration et la liaison exclusivement locale du lanceur, avec et sans simulation demandée ; le serveur est simulé pour ne pas ouvrir de socket.

### 10.4. Documentation modifiée

- `docs/INSTALLATION_WEB.md` et `web/README.md` : nouveau lancement local, paramètres de déploiement, recette navigateur HTTPS reportée.
- `docs/SECURITE_WEB.md` et `docs/CONTRATS_WEB.md` : garanties communes, différence entre les deux schémas, erreurs CSRF.
- `docs/AUTH_SECURITY_TESTS_WEB.md` : état de la correction du référent et limite des tests HTTPS simulés.
- `docs/GUIDE_REPRISE_BINOME.md` : lancement local sans TLS en conservant le port de ses exemples.
- `docs/evaluation-rbac/GUIDE_INTEGRATION.md`, `CONFIDENTIALITE_ET_SECURITE.md` et `README.md` (dans le même dossier) : mise à jour des instructions et contraintes du lot du binôme.
- `docs/JOURNAL_INTEGRATION_WEB.md` : historique conservé et présente entrée ajoutée pour expliquer la décision et chaque changement.

### 10.5. Validation attendue et limites

Depuis `web/`, exécuter `.\.venv\Scripts\python.exe -m pytest tests/test_local_csrf_integration.py tests/test_run_local.py -q` (6 cas) puis `.\.venv\Scripts\python.exe -m pytest tests -q` (483 cas attendus). Tester manuellement les parcours USER/ADMIN en HTTP local via `run_local.py --scenario medium`. Aucun certificat local, aucune migration, aucune dépendance nouvelle. Le résultat Pytest réel et le SHA sont à renseigner après validation. Les dépendances Flask/PyOTP ne sont pas disponibles dans l'environnement de préparation : les tests complets ne sont pas attestés. Les tests HTTPS simulés ne vérifient ni TLS ni le navigateur. Le déploiement (certificat reconnu, serveur WSGI, proxy de confiance, redirection HTTPS, stockage de quotas adapté et recette réelle) reste hors périmètre de la phase. Ne jamais exposer le lanceur local ni utiliser de véritables mots de passe en HTTP.


**Validation 3.3.5 révisée :** 483 tests réussis, aucun échec, selon le retour utilisateur. SHA, durée, recette HTTPS réelle non communiqués. Le développement reste HTTP local ; TLS futur reste hors périmètre.

## 11. Phase 3.3.6 — Validation fonctionnelle complète et création ADMIN

**Commit proposé :** `feat(auth): add secure admin provisioning and validate integrated workflows`
**État :** correctif préparé sur la base des 483 tests validés ; SHA et résultats de cette phase à renseigner.

### 11.1. Décision et justification

L'inscription publique force USER et ne doit jamais accepter un rôle provenant du formulaire. Jusqu'ici, un ADMIN de démonstration devait être créé ou promu manuellement dans le shell Flask. La commande `create-admin` fournit une procédure explicite, utilisable par chaque membre sur sa base locale, sans partager de compte, mot de passe ou secret MFA. Elle ne crée qu'un nouveau compte, sans modifier les comptes existants, et ne bypass ni le MFA ni la révocation. L'opérateur autorisé au terminal est la frontière de confiance ; aucun service distant de provisionnement n'est ajouté. La commande ne reçoit pas le mot de passe en argument et exige sa confirmation masquée. HTTP reste limité à la boucle locale, aucune modification de l'IA ou du schéma.

### 11.2. Fichiers applicatifs

- `web/app/modules/auth/services.py` : extrait la logique de création dans `_create_account(..., role=...)`, commune à `register_user` (USER imposé, signature publique inchangée) et `provision_admin` (ADMIN imposé). Pourquoi : éviter une seconde implémentation de normalisation, validation, Argon2id, contraintes d'unicité et rollback. Aucune route HTTP n'appelle `provision_admin`. Les comptes sont actifs, sans secret MFA ni session initiale, `auth_epoch=0` par défaut. Aucun changement du service de connexion.
- `web/app/modules/auth/cli.py` (créé) : enregistre une commande Click avec contexte Flask. Saisie interactive du nom, de l'email et du mot de passe masqué confirmé, refus du fallback getpass susceptible d'afficher la saisie, erreurs génériques pour les doublons et la persistance/Argon2id, code de sortie non nul en cas d'échec. Pourquoi : remplacer les manipulations SQL ad hoc par un provisionnement réutilisable et contrôlé. Pas de promotion, de compte automatique ni de mot de passe par défaut. Le terminal doit être interactif et autorisé.
- `web/app/__init__.py` : enregistre `create_admin` avec `app.cli.add_command`. Pourquoi : rendre la commande disponible depuis `flask --app run` sans créer d'endpoint HTTP. Le `init-db` et la migration précédente sont conservés.

### 11.3. Tests

- `web/tests/test_create_admin.py` (créé) : 13 cas. Succès avec normalisation, Argon2id et espaces significatifs, MFA non configuré et absence de session ; 6 entrées invalides ; confirmation différente ; doublons nom/email sans promotion ni écrasement et rollback permettant une création ultérieure ; erreur injectée après flush et rollback réel ; absence de route/argument mot de passe ; refus de la saisie non masquée. Les tests Click utilisent des entrées synthétiques, pas un véritable terminal.
- `web/tests/test_local_csrf_integration.py` : les 2 cas ADMIN existants (HTTP/HTTPS simulé) créent désormais l'ADMIN via CLI au lieu de promouvoir un USER en base. Toutes leurs assertions CSRF et transactionnelles sont conservées. Ajout d'un parcours complet paramétré pour les deux modes (2 nouveaux cas) : inscription USER avec tentative de rôle ADMIN, création CLI ADMIN, première connexion et enrôlement MFA réels, refus d'accès partiel et USER vers admin, trois résultats simulés, absence de modification de la base pendant les évaluations, désactivation/réactivation, rejet des anciens cookies, nouvelle connexion et déconnexion des deux rôles. Horloge TOTP contrôlée, pas d'identité simulée ni de serveur TLS.

### 11.4. Documents

- `docs/CONTRATS_WEB.md` : fixe la frontière CLI/HTTP et les garanties du provisionnement ; aucune modification du RBAC.
- `docs/INSTALLATION_WEB.md` : procédure `init-db`, `create-admin`, lancement HTTP et première connexion MFA.
- `docs/evaluation-rbac/ADMINISTRATION.md` : indique au binôme la nouvelle commande et renvoie à la recette.
- `web/README.md` : ajoute la commande facultative aux instructions et les liens de recette.
- `docs/RECETTE_FONCTIONNELLE_WEB.md` (créé) : 14 scénarios manuels, attendu et état à renseigner ; commandes de tests et limites. Aucune validation manuelle supposée.
- `docs/JOURNAL_INTEGRATION_WEB.md` : historique préservé, résultat 483 confirmé et présente entrée par fichier.

### 11.5. Validation et limites

483 + 13 + 2 = 498 tests attendus. Exécuter depuis `web/` `python -m pytest tests/test_create_admin.py tests/test_local_csrf_integration.py -q` puis la suite complète et `python -m pip check`. Les dépendances Flask/PyOTP manquent dans l'environnement de préparation ; la compilation et les vérifications statiques ne constituent pas une exécution des tests. La validation manuelle reste à renseigner dans la recette. Ne pas créer un second ADMIN si un compte existant suffit. Pas de mécanisme de récupération MFA, pas de déploiement TLS ni de modification du modèle Random Forest. Les commandes sont prévues pour la base déjà migrée à 3.3.4 (ou initialisée sur une nouvelle installation). Les phases graphiques et d'harmonisation globale des anciens documents restent à venir.


**Validation 3.3.6 :** l'utilisateur confirme que tous les tests sont fonctionnels. La suite attendue comportait 498 cas. Aucun SHA, durée ni compte rendu exhaustif de la recette manuelle n'a été communiqué.

## 12. Phase 3.3.7 — Harmonisation des interfaces

**Commit proposé :** `style(web): harmonize integrated interfaces`
**État :** correctif préparé à partir du ZIP fusionné et des correctifs 3.3.2 à 3.3.6, dont la version révisée HTTP local de 3.3.5. SHA et validation locale à renseigner.

### 12.1. Décision

Conserver la charte bleue et blanche existante et le travail visuel des deux membres. Centraliser les styles partagés plutôt que créer une nouvelle interface ou ajouter un framework. Les liens restent visibles sans JavaScript ; aucun changement de permissions. Le bandeau du profil, les trois niveaux de robustesse et le dialogue d'administration sont conservés.

### 12.2. Fichiers CSS

- `web/app/static/css/main.css` : tokens partagés de couleur de titre, fond bleu clair et ombre ; liens de navigation cohérents et actifs, boutons d'au moins 44 px, retour à la ligne sur mobile ; cartes auth/MFA, note d'information, QR et champs ; focus clavier et lien d'évitement. Pourquoi : uniformiser les composants sans modifier les routes et améliorer l'usage sur petit écran.
- `web/app/static/css/evaluation.css` : réutilise les tokens communs, rapproche le bouton principal et le titre des autres modules ; conserve les états de robustesse, le spinner et les règles de mouvement réduit. Pourquoi : conserver l'identité et les fonctionnalités du lot du binôme.
- `web/app/static/css/admin.css` : tokens communs, dialogue adapté aux petits écrans, zone de tableau positionnée relativement (évite le débordement de page dû notamment aux éléments masqués visuellement), aide au défilement et actions mobiles. Pourquoi : le tableau doit défiler sans élargir tout le document.
- `web/app/static/css/profile.css` : ombre, arrondis, titres et accents communs ; retire la règle de navigation spécifique au profil. Pourquoi : le profil conserve son bandeau de sécurité sans modifier la navigation globale.

### 12.3. Templates

- `web/app/templates/base.html` : lien d'évitement vers le contenu principal et `tabindex=-1` sur le main ; accès clavier direct.
- `web/app/templates/components/navbar.html` : marque Accueil comme page courante, sans ajouter de lien.
- `web/app/templates/components/nav_auth.html` : utilise la classe commune pour Mon profil, sans toucher aux conditions ni au formulaire de déconnexion.
- `web/app/templates/components/nav_evaluation.html` : supprime les utilitaires visuels spécifiques au profit du style commun ; conserve les décisions `can_evaluate`, `can_administer` et les valeurs `aria-current` du binôme.
- `web/app/templates/components/forms.html` : rattache les messages d'erreur à leur champ via `aria-describedby`, conserve l'aide existante de l'évaluation ; pas de changement de rendu des valeurs par WTForms, du contrôle Afficher/Masquer ou des champs cachés. Pourquoi : accessibilité des erreurs, sans fuite.
- `web/app/templates/auth/login.html` : icône locale SVG et encart de sécurité commun ; présentation plus proche de l'inscription.
- `web/app/templates/auth/register.html` : encart commun, suppression d'une classe d'espacement non utile ; règles et champs inchangés.
- `web/app/templates/mfa/setup.html` : repère étape 2/2 et QR adaptable à la largeur ; génération/activation/annulation et clé inchangées.
- `web/app/templates/mfa/verify.html` : même repère d'étape ; formulaire et code TOTP inchangés.
- `web/app/templates/index.html` : explique que le Random Forest sera intégré à l'étape 04 ; ne laisse plus croire à une analyse réelle en étape 03.
- `web/app/templates/admin/index.html` : aide au défilement et description accessible du tableau ; aucune modification des actions administratives, critères ou données.

### 12.4. Tests et documents

- `web/tests/test_admin.py` : ajoute le nouvel attribut `aria-describedby` à l’assertion exacte du conteneur de tableau vide ; conserve tous les attributs précédemment attendus et toutes les assertions de sécurité.
- `web/tests/test_ui_harmonization.py` (nouveau) : 6 cas (3 rôles sur l'accueil, 2 associations d'erreurs avec/sans aide préalable, 1 contrôle de la région du tableau). Vérifie l'accès clavier, les marqueurs de page, le maintien de la CSP et le non-réaffichage des mots de passe. Aucun test existant supprimé ni assoupli.
- `docs/DESIGN_WEB.md` : actualise la charte, les fichiers CSS réels et les conventions responsive/accessibilité.
- `docs/RECETTE_FONCTIONNELLE_WEB.md` : matrice de vérification graphique à 320/375, 768 et 1440 px, clavier et confidentialité.
- `docs/JOURNAL_INTEGRATION_WEB.md` : présente entrée, état de la phase 3.3.6 actualisé et historique conservé.

### 12.5. Validation et limites

Compilation des templates Jinja et analyse syntaxique Python/CSS réussies. Une prévisualisation Chromium hors ligne a rendu 11 états de templates à 320, 375, 768 et 1440 px (44 contrôles) avec contexte et champs fictifs ; après correction du débordement de la page admin, aucun débordement horizontal global détecté et lien d'évitement fonctionnel. Les CSS ont été intégrées uniquement dans la copie de prévisualisation hors ligne, les scripts et les icônes externes au document n'y ont pas été exécutés/chargés ; aucun style inline n'a été ajouté dans le projet. Le navigateur de préparation bloque les navigations HTTP locales, et Flask/PyOTP ne sont pas installés. Ce contrôle ne prouve pas le fonctionnement de l'application Flask ni de la CSP réelle, du dialogue JS ou de l'accessibilité complète.

Exécuter `python -m pytest tests/test_ui_harmonization.py -q` (6 cas), puis `python -m pytest tests -q` (504 cas attendus) et effectuer la recette visuelle sur l'application réelle. Aucun changement de services Python, JavaScript, base, secrets, HTTPS/CSRF, RBAC, MFA, modèle IA ou dépendances.


**Validation 3.3.7 :** l'utilisateur confirme les 504 tests réussis et la recette graphique réelle le 4 décembre 2026. Aucun relevé détaillé de durée, SHA ou mesures par écran n'a été fourni.

## 13. Phase 3.3.8 — Documentation et finalisation

**Commit proposé :** `docs(web): finalize step 03 and prepare AI integration` (SHA à renseigner après commit).

### Objectif et décision

Synchroniser les documents avec les sources du ZIP fusionné et les correctifs validés 3.3.2 à 3.3.7 (version révisée HTTP local pour 3.3.5). Conserver les rapports des lots individuels comme historique, avec un avertissement explicite. Les références actuelles sont le bilan, les contrats, la sécurité et les tests. Aucun code, modèle, dépendance, test ou fichier de configuration modifié.

### Fichiers et justification

| Fichier | Modification et pourquoi |
|---|---|
| `README.md` | Avancement réel, démarrage local, index documentaire et limites ; évite de présenter le web comme non réalisé. |
| `docs/ARCHITECTURE_WEB.md` | Factory, routes et dépendances intégrées, deux tables, lanceur local et commandes ; remplace la description future des modules. |
| `docs/AUTH_SECURITY_TESTS_WEB.md` | Ajoute un avertissement de portée historique et des liens vers les contrats finaux ; conserve les détails originaux du lot. |
| `docs/AUTH_WEB.md` | Ajoute un avertissement de portée historique et des liens vers les contrats finaux ; conserve les détails originaux du lot. |
| `docs/BILAN_ETAPE_03.md` | Nouveau bilan : périmètre livré, preuves, limites, checklist de clôture et préparation IA. |
| `docs/CONTRATS_WEB.md` | Route de confirmation, marqueurs MFA, durée et révocation, fichiers CSS et catalogue IA futur. |
| `docs/DATABASE_WEB.md` | Schéma complet AuthSession et contraintes ; précise les validations applicatives. |
| `docs/DESIGN_WEB.md` | Ajoute la confirmation de la recette graphique réelle. |
| `docs/DEVELOPPEMENT_WEB.md` | Historique de fusion et procédure prudente de clôture Git / nouvelle branche IA. |
| `docs/GUIDE_REPRISE_BINOME.md` | Reprise à partir du web intégré, installation, migration, tests, utilisation et passage à l’IA. |
| `docs/INSTALLATION_WEB.md` | Branche à confirmer, sauvegarde avant migration et référence finale ; conserve le HTTP local et le provisionnement sécurisé. |
| `docs/INTEGRATION_IA.md` | Plan étape 04, compatibilité de versions, configuration de prudence et catalogue ; ne touche pas à l’IA. |
| `docs/JOURNAL_INTEGRATION_WEB.md` | Ajoute la validation de 3.3.7 et la présente entrée sans supprimer l’historique. |
| `docs/LOGOUT_WEB.md` | Ajoute un avertissement de portée historique et des liens vers les contrats finaux ; conserve les détails originaux du lot. |
| `docs/MFA_REPLAY_WEB.md` | Ajoute un avertissement de portée historique et des liens vers les contrats finaux ; conserve les détails originaux du lot. |
| `docs/MFA_VERIFICATION_WEB.md` | Ajoute un avertissement de portée historique et des liens vers les contrats finaux ; conserve les détails originaux du lot. |
| `docs/MFA_WEB.md` | Ajoute un avertissement de portée historique et des liens vers les contrats finaux ; conserve les détails originaux du lot. |
| `docs/PROFILE_WEB.md` | Ajoute un avertissement de portée historique et des liens vers les contrats finaux ; conserve les détails originaux du lot. |
| `docs/RATE_LIMIT_WEB.md` | Ajoute un avertissement de portée historique et des liens vers les contrats finaux ; conserve les détails originaux du lot. |
| `docs/RECETTE_FONCTIONNELLE_WEB.md` | Enregistre les validations globales sans inventer de résultats par scénario. |
| `docs/SECURITE_WEB.md` | Protections réellement actives, quotas, révocation, CLI et limites de déploiement. |
| `docs/SESSIONS_LIFECYCLE_WEB.md` | Remplace l’exemple de désactivation antérieur à auth_epoch par le contrat réel et ses tests. |
| `docs/SESSIONS_WEB.md` | Résumé actuel des deux états, jetons et version de compte. |
| `docs/TESTS_WEB.md` | Résultats par jalon, inventaire des familles, isolation et limites des preuves. |
| `docs/evaluation-rbac/ADMINISTRATION.md` | Raccordement réel de la révocation, version de compte et maintien du refus sécurisé. |
| `docs/evaluation-rbac/CONFIDENTIALITE_ET_SECURITE.md` | Révocation intégrée et intégrité des deux tables. |
| `docs/evaluation-rbac/GUIDE_INTEGRATION.md` | Identifie clairement le rapport historique à 240 tests et renvoie vers la référence intégrée ; conserve les preuves initiales du binôme. |
| `docs/evaluation-rbac/RBAC_ET_NAVIGATION.md` | Actualise les marqueurs partiels, réponses HTTP et formulaire de déconnexion. |
| `docs/evaluation-rbac/README.md` | Identifie clairement le rapport historique à 240 tests et renvoie vers la référence intégrée ; conserve les preuves initiales du binôme. |
| `docs/evaluation-rbac/TESTS_ET_VALIDATION.md` | Identifie clairement le rapport historique à 240 tests et renvoie vers la référence intégrée ; conserve les preuves initiales du binôme. |
| `web/README.md` | Démarrage, CLI ADMIN, simulation et référence à 504 tests ; retire les anciennes hypothèses du socle. |

### Validation et limites

Base confirmée : 504 tests et recette graphique réelle. Cette phase est documentaire : vérification de l'intégrité du correctif et des liens locaux, sans exécution indépendante de Flask. Les fichiers historiques peuvent mentionner des tâches autrefois en attente ; le bandeau délimite leur périmètre. Aucune durée, couverture, recette HTTPS réelle ou SHA final n'est inventé. La migration sur les bases locales et les résultats détaillés de recette fonctionnelle ne sont pas documentés séparément.

Installer le correctif, vérifier les modifications Markdown, exécuter la suite si nécessaire pour contrôler la version finale, puis effectuer le commit et le push. Confirmer la branche de référence et la fusion en binôme avant de créer une branche de travail IA. Le choix de prudence et les versions d'inférence restent à confirmer à l'étape 04. Aucun fichier `ai/` modifié.


## Complément documentaire après 3.3.8 — Regroupement du lot auth/MFA

Commit proposé : `docs(web): organize auth and MFA documentation`.

Objectif : adopter une structure symétrique à `docs/evaluation-rbac/` et faciliter la consultation du travail de chacun. Les dix documents suivants sont déplacés de `docs/` vers `docs/auth-mfa/` sans changement de fond. Les anciens chemins des entrées précédentes décrivent l'état du dépôt à la date de chaque phase et sont volontairement conservés.

| Fichier | Modification et justification |
|---|---|
| `AUTH_WEB.md` | Déplacement vers `docs/auth-mfa/`; liens relatifs vers les références communes adaptés. |
| `MFA_WEB.md` | Déplacement vers `docs/auth-mfa/`; liens relatifs vers les références communes adaptés. |
| `MFA_VERIFICATION_WEB.md` | Déplacement vers `docs/auth-mfa/`; liens relatifs vers les références communes adaptés. |
| `MFA_REPLAY_WEB.md` | Déplacement vers `docs/auth-mfa/`; liens relatifs vers les références communes adaptés. |
| `SESSIONS_WEB.md` | Déplacement vers `docs/auth-mfa/`; liens relatifs vers les références communes adaptés. |
| `SESSIONS_LIFECYCLE_WEB.md` | Déplacement vers `docs/auth-mfa/`; contenu inchangé. |
| `PROFILE_WEB.md` | Déplacement vers `docs/auth-mfa/`; liens relatifs vers les références communes adaptés. |
| `LOGOUT_WEB.md` | Déplacement vers `docs/auth-mfa/`; liens relatifs vers les références communes adaptés. |
| `RATE_LIMIT_WEB.md` | Déplacement vers `docs/auth-mfa/`; liens relatifs vers les références communes adaptés. |
| `AUTH_SECURITY_TESTS_WEB.md` | Déplacement vers `docs/auth-mfa/`; liens relatifs vers les références communes adaptés. |
| `docs/auth-mfa/README.md` | Index du lot et renvois vers les documents communs et le lot évaluation/RBAC. |
| `README.md` | Ajoute les deux index de lots pour faciliter la navigation. |
| `web/README.md` | Ajoute les liens vers les deux dossiers de documentation. |
| `docs/DATABASE_WEB.md` | Actualise le lien vers le cycle de vie des sessions. |
| `docs/JOURNAL_INTEGRATION_WEB.md` | Trace la réorganisation et conserve l'historique. |

Les guides communs, notamment `GUIDE_REPRISE_BINOME.md`, restent à la racine de `docs/`. Aucun code, test, schéma, modèle IA ni règle de sécurité n'est modifié. La référence de validation reste les 504 tests annoncés réussis et la recette graphique validée ; aucune nouvelle exécution de tests applicatifs n'est revendiquée pour cette réorganisation.
