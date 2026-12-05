# SécuLog — Intégration web et validation sécurisée de l'évaluation IA

**Phase 4.2 — Branche `feat/ai-web`**  
**Date de rédaction : 5 décembre 2026**

Ce document complète [CONTRATS_COMMUNS.md](CONTRATS_COMMUNS.md) et [SERVICE_IA.md](SERVICE_IA.md). Il décrit la couche web de l'évaluation réelle, les protections conservées et la procédure de validation avant la fusion en phase 4.3.

> Périmètre de vérification : documentation établie à partir de l'archive de départ de la phase 4.2, du guide de reprise, des modifications réalisées ou proposées pendant la phase et des retours de validation communiqués. Le dernier état du dépôt local et le bilan chiffré de la suite complète restent à contrôler avant clôture. Les commandes ci-dessous permettent de compléter ce bilan sans supposer de résultats.

## 1. Objectif et périmètre

La phase 4.2 adapte l'application Flask au véritable service Random Forest intégré en 4.1. Elle retire les états et paramètres historiques de simulation, vérifie la restitution des résultats et adapte les tests web sans affaiblir les protections existantes.

Le modèle entraîné, ses caractéristiques, les règles d'inférence, le seuil, le contrôle de prudence et les références communes sont conservés. Aucun réentraînement, recours à zxcvbn à l'exécution, recalcul de la classification côté web ou résultat de secours fictif n'est autorisé. L'authentification, le MFA et l'administration restent hors du périmètre de modification fonctionnelle de cette phase.

## 2. Architecture et fonctionnement

```text
Utilisateur authentifié avec MFA
    |
    v
POST /evaluation/ — CSRF, contrôle d'accès, quota
    |
    v
PasswordEvaluationForm — validation de l'entrée
    |
    v
services.evaluate_password(password)
    |
    +--> model_loader.py — modèle et configuration de confiance
    |
    v
features.py → Random Forest → seuil + contrôle de prudence
    |
    v
Classe et recommandations du pipeline original
    |
    v
Validation du contrat et projection des deux clés autorisées
    |
    v
Nettoyage du champ → rendu HTML du résultat
```

Flask et le pipeline IA s'exécutent dans le même processus Python. Les artefacts de référence sont `ai/models/password_strength_rf.joblib` et `ai/models/model_config.json`. Le chargement est paresseux et unique par processus après réussite, avec contrôle d'intégrité et verrou de chargement. Le GET ne déclenche aucune inférence. Aucun cache des mots de passe, caractéristiques ou résultats n'est prévu.

| Paramètre | Configuration de référence |
|---|---|
| Modèle | Random Forest 1.0, déjà entraîné |
| Caractéristiques | 9, extraites par `features.py` |
| Seuil de la classe Fort | 0,50 |
| Contrôle de prudence | `use_safety_control: true` |
| Longueur maximale | 72 caractères Python (points de code Unicode) |
| Classes | Faible, Moyen, Fort |

Les anciennes métriques scientifiques obtenues avec la prudence désactivée ne décrivent pas nécessairement la configuration finale. Une mesure de performance du modèle avec prudence activée relève d'une évaluation scientifique distincte. Les tests web vérifient la fidélité de l'intégration, pas la qualité universelle du classificateur.

## 3. Fichiers concernés

Les chemins sont relatifs à la racine du dépôt.

| Fichier | Responsabilité |
|---|---|
| `web/app/modules/evaluation/routes.py` | Route, appel du service, validation de sortie et traitement des erreurs. |
| `web/app/modules/evaluation/forms.py` | Validation de l'entrée, limite de longueur ; conservé. |
| `web/app/modules/evaluation/contracts.py` | Classes et catalogue de recommandations ; contrat commun conservé. |
| `web/app/modules/evaluation/services.py` | Adaptateur vers le pipeline IA réel ; responsabilité 4.1. |
| `web/app/modules/evaluation/model_loader.py` | Chargement et contrôle des artefacts ; responsabilité 4.1. |
| `web/app/templates/evaluation/index.html` | Formulaire, alertes, suppression des états de simulation. |
| `web/app/templates/evaluation/_result.html` | Niveau, jauge et avertissement sur les limites de l'estimation. |
| `web/app/templates/evaluation/_recommendations.html` | Liste dynamique des conseils et état de liste vide. |
| `web/app/static/css/evaluation.css` | Nettoyage des styles de simulation. |
| `web/app/static/js/evaluation.js` | Chargement, remise à zéro du champ et navigation vers le résultat ; conservé. |
| `web/run_local.py`, `web/.env.example` | Configuration de lancement local sans scénario fictif. |
| `web/tests/` | Adaptation et renforcement des tests web. |

## 4. Contrat et traitement HTTP

### 4.1. Route d'évaluation

`GET /evaluation/` affiche le formulaire à un utilisateur autorisé sans appeler le modèle. `POST /evaluation/` valide le formulaire avant l'appel au service. La chaîne est transmise telle quelle : pas de `strip`, de normalisation, de changement de casse ni de troncature. Les espaces et caractères Unicode sont acceptés dans la limite prévue ; l'entrée vide ou supérieure à 72 caractères est rejetée.

La route importe directement `recommendations_are_approved` depuis `contracts.py`. Elle conserve `authenticated_required`, la limitation de 30 POST par minute (sans remplacer les limites globales) et les protections Flask existantes. Dans un bloc `finally`, les attributs `form.password.data` et `form.password.raw_data` sont remis à `None` avant le rendu, y compris en cas d'erreur.

### 4.2. Sortie du service

```python
def evaluate_password(password: str) -> dict:
    ...
```

Exemple de structure conforme (illustration du contrat, pas une prédiction sur un mot de passe particulier) :

```python
{
    "strength": "medium",
    "recommendations": ["Privilégiez un mot de passe plus long."],
}
```

| Classe IA | Valeur web | Libellé | Segments actifs |
|---|---|---|---:|
| 0 | `weak` | Faible | 1 |
| 1 | `medium` | Moyen | 2 |
| 2 | `strong` | Fort | 3 |

La fonction `_get_displayable_result` valide la structure, la classe et les recommandations ; elle ne transmet au template que `strength` et `recommendations`. Des clés supplémentaires éventuelles sont ignorées. Les recommandations doivent appartenir au catalogue commun de cinq chaînes et leur ordre est conservé. Le service réel en produit au moins une ; le validateur web accepte aussi une liste vide conformément au contrat historique. Le web n'impose pas de conseil en fonction de la classe.

### 4.3. Réponses et erreurs

| Situation | HTTP | Comportement |
|---|---:|---|
| GET autorisé | 200 | Formulaire normal, sans fausse indisponibilité. |
| POST valide, service disponible | 200 | Niveau et recommandations. |
| Formulaire invalide ou CSRF invalide | 400 | Rejet sans appel au service. |
| Requête trop volumineuse | 413 | Rejet par les protections existantes (limite de corps : 16 Kio). |
| Quota dépassé | 429 | Rejet sans inférence supplémentaire. |
| Erreur inattendue ou sortie non conforme | 500 | Message générique, aucun résultat de secours. |
| `EvaluationUnavailableError` | 503 | Message générique d'indisponibilité, aucun résultat de secours. |
| Accès non autorisé, MFA incomplet, compte désactivé | Selon les protections existantes | Accès refusé ou redirection d'authentification selon le parcours. |

Messages de la route :

- 503 : « Le service d’évaluation est actuellement indisponible. »
- 500 : « Une erreur est survenue pendant l’évaluation. Réessayez plus tard. »

Les détails techniques des exceptions, les chemins internes et les mots de passe ne doivent pas être affichés ou journalisés.

## 5. Interface et retrait de la simulation

Le formulaire existant est conservé : saisie masquée, bouton Afficher/Masquer, message de confidentialité, état de chargement, résultat dynamique et défilement vers la carte de résultat. Les trois niveaux sont affichés à partir de la sortie réelle. La jauge et les conseils ne réalisent aucune inférence côté navigateur.

La condition historique `elif not simulated and evaluation_result is none` est supprimée pour éviter une alerte erronée sur GET. La route ne transmet plus de variable `simulated` au template, et la note d'aperçu fictif ainsi que ses styles ne sont plus nécessaires. Le résultat rappelle qu'une estimation de robustesse ne garantit pas la sécurité du mot de passe.

Le JavaScript existant réinitialise le champ lors de `pagehide` et au retour dans l'historique (`pageshow`), et restaure l'état du bouton. Le champ est également vidé côté serveur avant rendu. Aucun résultat précédent ne doit être présenté comme la réponse à une nouvelle soumission invalide ou échouée.

## 6. Lancement et environnement

Depuis la racine du dépôt, sous PowerShell :

```powershell
cd web
if (-not (Test-Path .venv/Scripts/python.exe)) {
    python -m venv .venv
}
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Utiliser l'environnement d'inférence compatible validé en phase 4.1 (Python 3.13.3 dans la référence ; scikit-learn 1.9.1 dans `requirements-inference.txt`). Le fichier `requirements.txt` inclut les dépendances d'inférence ; ne pas installer les dépendances d'entraînement `ai/requirements.txt` dans le web. Relever la version Python réellement utilisée.

Conserver le fichier `web/.env` local, en particulier les clés existantes `SECRET_KEY` et `MFA_ENCRYPTION_KEY`. Ne pas les versionner ni les partager. En cas de nouvelle installation, suivre [le guide de reprise](../GUIDE_REPRISE_BINOME.md) pour les secrets, l'initialisation de la base et la création d'un administrateur. Sur une base existante, effectuer une sauvegarde avant toute opération d'initialisation ou migration.

```powershell
.\.venv\Scripts\python.exe run_local.py
# Autre port, si nécessaire :
.\.venv\Scripts\python.exe run_local.py --port 5002
```

L'adresse par défaut est `http://127.0.0.1:5001/evaluation/`. Se connecter et terminer le MFA. Le lanceur impose la boucle locale, le profil `development`, les cookies compatibles HTTP local et le stockage des quotas en mémoire pour ce processus ; le débogueur et le rechargement automatique restent désactivés. En déploiement, utiliser HTTPS et les réglages sécurisés adaptés, pas le lanceur local.

L'argument `--scenario` doit être rejeté. Les variables `EVALUATION_MOCK_ENABLED` et `EVALUATION_MOCK_SCENARIO` ne font plus partie de la configuration de lancement ; les retirer du `.env` local si elles subsistent. La fonction de compatibilité `is_evaluation_simulated()` de la phase 4.1 retourne toujours `False` et ne doit plus être utilisée par la route. Sa suppression éventuelle doit être coordonnée avec le binôme. Des références aux anciens paramètres peuvent légitimement subsister dans les tests de non-régression ou dans l'historique documentaire.

## 7. Confidentialité et sécurité

Les mots de passe soumis à l'évaluation ne sont pas des mots de passe de connexion. L'évaluation ne doit persister ni l'entrée, ni son empreinte, ni ses caractéristiques, ni un historique individuel des résultats.

| Surface | Protection ou vérification |
|---|---|
| Requête HTTP | Soumission POST ; pas de mot de passe dans l'URL générée par l'application. |
| Traitement | Transmission exacte en mémoire au service local ; pas d'appel à un service IA distant. |
| Base et fichiers | Pas d'écriture liée à l'évaluation ; snapshots et observation SQL dans les tests. |
| Session et cookies | Pas de stockage des mots de passe évalués ou de leurs résultats ; authentification conservée. |
| Rendu HTML | Projection des deux clés autorisées, recommandations du catalogue, champ nettoyé. |
| Logs et erreurs | Messages génériques ; pas de détail technique contenant l'entrée. |
| Navigateur | Pas de stockage applicatif de l'entrée ; `Cache-Control: no-store`, remise à zéro du champ. |
| Accès et requêtes | MFA, RBAC, CSRF, quota, taille maximale et en-têtes de sécurité conservés. |

Les tests contrôlent notamment CSP (`form-action 'self'`, `connect-src 'self'`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` dans le profil de test concerné et `Permissions-Policy`. Les profils HTTP local et HTTPS de déploiement doivent conserver leurs comportements respectifs de CSRF et cookies.

**Limites :** le mot de passe transite nécessairement en mémoire et dans le corps de la requête POST. Il peut être visible dans les outils de développement, et HTTP local ne fournit pas le chiffrement du transport d'HTTPS. La remise à zéro d'un champ n'est pas un effacement garanti de toutes les copies en mémoire. `no-store` ne garantit pas l'effacement de tout historique ou de toute trace créée par un navigateur, une extension, un proxy ou une instrumentation externe. Les tests ne démontrent pas une absence absolue de fuite dans tous les environnements. N'utiliser que des chaînes synthétiques lors des recettes et ne pas exporter de captures réseau contenant des données sensibles.

## 8. Tests fonctionnels et de sécurité

### 8.1. Fixtures communes

- `fake_ai_service` : remplace exclusivement `routes.evaluate_password` pendant un test. Permet de contrôler classes, conseils, sorties invalides et exceptions sans modifier les protections Flask ni le validateur.
- `ai_reference_cases` : charge les 15 exemples synthétiques versionnés dans `web/tests/fixtures/ai_reference.json`, générés à partir du pipeline original avec prudence activée. Les résultats attendus ne doivent pas être recalculés depuis le web ni modifiés pour faire réussir les tests.

### 8.2. Couverture prévue par les fichiers adaptés

| Fichier | Vérifications |
|---|---|
| `test_evaluation_routes.py` | GET sans inférence, validation des entrées, trois classes, ordre des conseils, références réelles, erreurs, accès, CSRF, quota, taille et indépendance des soumissions. |
| `test_run_local.py` | Boucle locale, port par défaut et personnalisé, ports invalides, rejet de `--scenario`. |
| `test_local_csrf_integration.py` | Parcours USER/ADMIN en HTTP et HTTPS, CSRF, évaluation contrôlée et réelle, non-régression. |
| `test_admin_session_integration.py` | Désactivation, réactivation, révocation des sessions, concurrence et migration de base. |
| `test_evaluation_privacy.py` | Succès réel et contrôlé, indisponibilité, exception, sorties non conformes, absence de persistance, entrées bloquées, RBAC. |
| `test_ai_contracts.py`, `test_ai_inference.py`, `test_evaluation.py` | Contrats communs, chargeur et parité du service IA (tests de référence conservés). |

La version préparée de `test_evaluation_privacy.py` comprend 20 cas paramétrés. Elle vérifie les réponses, les journaux capturés, la session décodée, les en-têtes, les paramètres SQL et l'état de la base et du dossier temporaire isolé. Elle recherche notamment le marqueur synthétique, des représentations encodées, des empreintes SHA-1/SHA-256/SHA-512 et des noms distinctifs de caractéristiques. Ces vérifications sont ciblées, non exhaustives.

### 8.3. Commandes de validation

Depuis `web/`, serveur arrêté :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_evaluation_routes.py tests/test_run_local.py tests/test_local_csrf_integration.py tests/test_admin_session_integration.py -q --tb=short --basetemp=.pytest_cache/tmp-integration

.\.venv\Scripts\python.exe -m pytest tests/test_evaluation_privacy.py -q --tb=short --basetemp=.pytest_cache/tmp-privacy

.\.venv\Scripts\python.exe -m pytest tests -q --tb=short --basetemp=.pytest_cache/tmp-full

.\.venv\Scripts\python.exe -m pip check
```

Pytest peut supprimer le contenu du dossier désigné par `--basetemp` avant une exécution : utiliser uniquement un répertoire réservé aux tests, jamais le dossier des données réelles, et ne pas lancer deux suites simultanément avec le même chemin.

### 8.4. Bilan constaté pendant la phase

| Validation | Résultat communiqué |
|---|---|
| Contrats IA (`test_ai_contracts.py`) | 14 tests réussis. |
| Route, sélection 4.2.1 | 22 tests réussis, 26 désélectionnés. |
| Interface 4.2.2 | Validation confirmée par le membre chargé de la phase. |
| Parité web des 15 références et erreurs (4.2.3–4.2.4) | Poursuite de la phase ; détail des sorties Pytest non transmis. |
| Lanceur local (4.2.5) | Résultats chiffrés non transmis. |
| Tests d'intégration CSRF et sessions (4.2.6) | Blocage Windows résolu avec `--basetemp` ; réussite signalée, total final non transmis. |
| Tests automatisés de confidentialité (4.2.7) | Bilan Pytest final à renseigner. |
| Recette manuelle de confidentialité | 8 vérifications sur 8 validées le 05/12/2026. |
| Suite complète sans exclusion | À renseigner avant clôture. |
| `pip check` final | À renseigner avant clôture. |

À compléter à partir de la dernière exécution locale (ne pas additionner les tests ciblés, qui peuvent se recouper) :

```text
Commit testé :
Version Python :
Suite complète : … passed / … failed / … errors / … skipped / … warnings
Durée :
pip check :
Date de validation :
```

## 9. Recette manuelle — confidentialité

Recette réalisée dans Microsoft Edge sur l'application locale, après authentification et MFA, avec un mot de passe synthétique. Les huit points suivants ont été confirmés par le membre chargé de la phase le 5 décembre 2026.

| Vérification | Procédure | État |
|---|---|---|
| Méthode POST | DevTools → Network → Headers → Request Method. | Validé |
| Confidentialité de l'URL | Barre d'adresse et Request URL, sans paramètre contenant le mot de passe. | Validé |
| Stockage du navigateur | Application → Local Storage, Session Storage, IndexedDB, cookies, cache. | Validé |
| Requêtes externes | Network → All, contrôle des destinations pendant une évaluation. | Validé |
| Cache HTTP | Response Headers → `Cache-Control: no-store`. | Validé |
| Nettoyage du formulaire | Champ vide, y compris après Afficher/Masquer. | Validé |
| Navigation et actualisation | Retour navigateur et rafraîchissement sans réapparition du mot de passe. | Validé |
| Journaux serveur | Absence de la chaîne synthétique dans le terminal. | Validé |

La recette manuelle complète les tests automatisés. Une éventuelle demande du navigateur de renvoyer un formulaire POST doit être annulée pendant cette recette ; elle ne prouve pas à elle seule une persistance applicative. Les cookies de session nécessaires à l'authentification sont normaux ; leur contenu est contrôlé plus précisément par les tests automatisés.

## 10. Difficultés rencontrées

| Difficulté | Résolution ou conduite retenue |
|---|---|
| Dépendance `email_validator` absente, 22 erreurs d'initialisation | Synchronisation du venv avec `web/requirements.txt`, puis 22 tests de route réussis. |
| Anciennes assertions de simulation incompatibles avec les résultats réels | Migration vers les fixtures communes et les références du vrai pipeline ; ne pas modifier les prédictions attendues pour faire passer les tests. |
| Erreur 500 lors d'une inscription locale | Incident déclaré résolu par le membre ; une vérification de l'initialisation de la base avait été proposée. Cause exacte non confirmée. |
| `PermissionError: [WinError 5]` dans le dossier temporaire de Pytest sous Windows | Utilisation de `--basetemp=.pytest_cache/tmp-integration` ; contournement confirmé sans modification des permissions globales ou des tests. |

## 11. Récapitulatif et transmission

| Tâche | Livrable |
|---|---|
| 4.2.1 | Adaptation de la route au service réel. |
| 4.2.2 | Retrait des états et indications de simulation. |
| 4.2.3 | Vérification du rendu des classes et conseils issus des références IA. |
| 4.2.4 | Validation des états HTTP et erreurs génériques. |
| 4.2.5 | Lanceur et configuration sans scénario fictif. |
| 4.2.6 | Migration des tests fonctionnels vers les fixtures communes. |
| 4.2.7 | Tests renforcés de confidentialité et recette manuelle. |
| 4.2.8 | Présent document et préparation de la transmission. |

Avant le push, vérifier que la suite complète passe sans exclusion, compléter le bilan réel en section 8.4, contrôler les modifications et commiter les fichiers de la phase qui ne l'ont pas encore été. Ne pas ajouter `.env`, `.venv`, bases locales, caches, journaux ou données d'évaluation au dépôt.

Depuis la racine du dépôt :

```powershell
git status
git branch --show-current
git fetch origin
git diff --stat origin/feat/ai-integration...HEAD
git diff --check
git grep -n -E 'EVALUATION_MOCK|is_evaluation_simulated|--scenario' -- web
```

Examiner les références restantes : les tests de rejet d'anciens paramètres et le symbole de compatibilité du service sont distincts d'un simulateur actif. Vérifier que les fichiers communs et les artefacts IA n'ont pas subi de modifications non concertées.

```powershell
git add docs/integration-ia/EVALUATION_WEB.md
git commit -m "docs(web): document secure AI evaluation integration"
git push origin feat/ai-web
```

La phase 4.3 prendra en charge la fusion vers `feat/ai-integration`, les éventuels conflits, la nouvelle exécution de la suite complète et la recette globale après fusion. La mise à jour générale du README et des guides relève de la phase 4.4.

## Références internes

- [Contrats communs de l'intégration IA](CONTRATS_COMMUNS.md)
- [Service IA](SERVICE_IA.md)
- [Sécurité web](../SECURITE_WEB.md)
- [Confidentialité et sécurité de l'évaluation](../evaluation-rbac/CONFIDENTIALITE_ET_SECURITE.md)
- [Tests et validation de l'évaluation](../evaluation-rbac/TESTS_ET_VALIDATION.md)
- [Guide de reprise du binôme](../GUIDE_REPRISE_BINOME.md)

Les documents historiques peuvent encore mentionner le simulateur ou d'anciens totaux de tests ; les contrats communs et l'état du code intégré prévalent pour la phase 4.2.
