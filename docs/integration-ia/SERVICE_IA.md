# SécuLog — Intégration technique du service IA

**Phase 4.1 — Branche `feat/ai-model` — Responsable : Anaïs**

Ce document décrit l'intégration du modèle entraîné dans le service Flask, les garanties de sécurité, les interfaces et les tests. Il complète [CONTRATS_COMMUNS.md](CONTRATS_COMMUNS.md), qui reste la référence pour les interfaces partagées avec la phase 4.2.

> Configuration finale retenue : contrôle de prudence obligatoire (`use_safety_control: true`). Cette évolution explicite de la politique d’inférence nécessite une nouvelle validation locale et la synchronisation avec la phase 4.2. Les résultats historiques ci-dessous ne sont pas des résultats de cette nouvelle configuration.

## 1. Objectifs et périmètre

L'application estime la robustesse d'un mot de passe et fournit des recommandations. La phase 4.1 remplace le service simulé par le pipeline Random Forest développé aux étapes 01 et 02. Elle ne réentraîne pas le modèle et ne modifie ni ses caractéristiques ni sa logique de prédiction ou de recommandations.

Flask et l'IA s'exécutent dans le même processus Python : aucun microservice, serveur IA supplémentaire ou échange HTTP interne n'est nécessaire. Le modèle est chargé localement, à la demande. Les routes, templates, protections HTTP et lanceur relèvent de la phase 4.2 ; la recette globale relève de la phase 4.3.

## 2. Architecture et responsabilités des fichiers

```text
ai/
├── models/
│   ├── password_strength_rf.joblib
│   └── model_config.json
└── src/
    ├── features.py
    └── inference.py
web/
├── requirements.txt
├── requirements-inference.txt
├── app/modules/evaluation/
│   ├── contracts.py
│   ├── forms.py
│   ├── model_loader.py
│   ├── services.py
│   └── routes.py
└── tests/
    ├── ai_test_fixtures.py
    ├── generate_ai_reference.py
    ├── fixtures/ai_reference.json
    ├── conftest.py
    ├── test_ai_contracts.py
    ├── test_evaluation.py
    └── test_ai_inference.py
docs/integration-ia/
├── CONTRATS_COMMUNS.md
└── SERVICE_IA.md
```

| Fichier | Rôle |
|---|---|
| `ai/models/password_strength_rf.joblib` | Artefact Random Forest entraîné, immuable pour cette intégration. |
| `ai/models/model_config.json` | Configuration de référence : colonnes, classes, seuil, prudence, longueur maximale, versions et métriques. |
| `ai/src/features.py` | Extraction des neuf caractéristiques numériques. |
| `ai/src/inference.py` | Prédiction, seuil, contrôle de prudence optionnel et recommandations originales. Seuls les imports sont adaptés. |
| `web/app/modules/evaluation/model_loader.py` | Chargement paresseux, contrôle d'intégrité et de compatibilité, cache et verrou. |
| `web/app/modules/evaluation/services.py` | Validation des entrées, appel du pipeline et adaptation de la sortie ; traitement générique des erreurs. |
| `web/app/modules/evaluation/contracts.py` | Correspondance des classes et catalogue commun des recommandations. Inchangé. |
| `web/app/modules/evaluation/forms.py` | Validation du formulaire et constante `MAX_PASSWORD_LENGTH`. Inchangé dans cette phase. |
| `web/app/modules/evaluation/routes.py` | Authentification et traitement HTTP : responsabilité 4.2. |
| `web/tests/fixtures/ai_reference.json` | Références synthétiques versionnées provenant du pipeline original. |
| `web/tests/test_evaluation.py` | Tests du service, de ses erreurs, de son contrat et de sa confidentialité. |
| `web/tests/test_ai_inference.py` | Tests permanents du chargeur, de parité et de non-persistance. |

## 3. Environnement et dépendances

La configuration d'entraînement indique Python `3.14.0`. L'environnement Windows utilisé pour les validations de la phase 4.1 est Python `3.13.3`. L'installation des dépendances et le chargement du modèle ont été confirmés localement par la responsable de cette phase. La compatibilité ne doit pas être supposée pour une autre version de Python ou de scikit-learn : rejouer les tests sur tout nouvel environnement.

`web/requirements.txt` inclut `-r requirements-inference.txt`. Les versions figées sont :

| Bibliothèque | Version | Utilité |
|---|---|---|
| scikit-learn | 1.9.1 | Exécution du Random Forest et contrôles de compatibilité. |
| joblib | 1.6.0 | Désérialisation du modèle entraîné. |
| numpy | 2.5.5 | Calculs sur les tableaux et probabilités. |
| pandas | 3.1.2 | Construction du DataFrame dans l'ordre des colonnes. |
| scipy | 1.18.1 | Dépendance scientifique de scikit-learn. |
| threadpoolctl | 3.8.0 | Gestion des pools de threads numériques. |

Installation depuis la racine du dépôt sous PowerShell, avec un environnement `web/.venv` existant :

```powershell
.\web\.venv\Scripts\python.exe --version
.\web\.venv\Scripts\python.exe -m pip install -r web/requirements.txt
.\web\.venv\Scripts\python.exe -m pip check
.\web\.venv\Scripts\python.exe -m pip show zxcvbn
```

`pip check` doit indiquer `No broken requirements found.` L'absence de zxcvbn est attendue. Ne pas installer `ai/requirements.txt` dans l'environnement web : les bibliothèques d'entraînement ne sont pas nécessaires à l'inférence. zxcvbn a uniquement servi à générer les pseudo-étiquettes ; il n'intervient pas dans la classification web.

## 4. Configuration et caractéristiques du modèle

| Paramètre JSON | Valeur de référence |
|---|---|
| `model_name` | `Random Forest` |
| `model_version` | `1.0` (chaîne) |
| `sklearn_version` | `1.9.1` |
| `python_version` | `3.14.0` (entraînement) |
| `threshold_strong` | `0.5` |
| `use_safety_control` | `true` (obligatoire) |
| `max_input_length` | `72` caractères (points de code Python, pas octets) |
| `classes` | `0: Faible`, `1: Moyen`, `2: Fort` |

Les neuf caractéristiques sont extraites dans cet ordre :

| N° | Nom | Signification |
|---:|---|---|
| 1 | `length` | Longueur de la chaîne originale. |
| 2 | `lowercase_count` | Nombre de minuscules ASCII. |
| 3 | `uppercase_count` | Nombre de majuscules ASCII. |
| 4 | `digit_count` | Nombre de chiffres ASCII. |
| 5 | `special_count` | Nombre de caractères hors lettres et chiffres ASCII, incluant les espaces et caractères Unicode concernés. |
| 6 | `character_types` | Nombre de catégories non vides parmi les quatre précédentes. |
| 7 | `unique_ratio` | Nombre de caractères distincts divisé par la longueur. |
| 8 | `max_repetition` | Longueur de la plus grande répétition consécutive. |
| 9 | `has_sequence` | Présence d'une suite ascendante ou descendante de trois lettres ASCII ou chiffres consécutifs ; détection insensible à la casse. |

Le service transmet la chaîne originale intacte. La conversion locale en minuscules dans `has_sequence()` appartient à l'extracteur original et ne constitue pas une normalisation de l'entrée par le service.

## 5. Importation du pipeline

`inference.py` conserve la compatibilité avec les deux contextes d'exécution :

```python
if __package__:
    from .features import extract_features
else:
    from features import extract_features
```

Dans `services.py`, `_import_ai_pipeline()` retrouve la racine du dépôt via `Path(__file__).resolve().parents[4]`, l'ajoute à `sys.path` si nécessaire, puis importe `evaluer_mot_de_passe` depuis `ai.src.inference`.

L'importation est effectuée au besoin, sans exiger un `PYTHONPATH` manuel. Les scripts d'entraînement qui importent `inference` depuis `ai/src` restent compatibles. Il n'y a aucune duplication du pipeline.

## 6. Chargement sécurisé du modèle

### 6.1. Intégrité et origine de confiance

Le chargeur utilise exclusivement les deux chemins locaux de `ai/models/` résolus à partir de son fichier source. Aucun chemin fourni par l'utilisateur n'est accepté.

L'artefact original de l'archive contient 13 700 913 octets. Son empreinte SHA-256 est :

```text
c8703efd0985bbf49e88f79e20eadbb5b45809614a371ca95e5819fba222fb1f
```

Elle correspond au champ `model_sha256` de `web/tests/fixtures/ai_reference.json` et à la constante `_MODEL_SHA256` du chargeur proposé. La référence est fixée dans le chargeur afin de ne pas dépendre des fichiers de tests en production.

Joblib repose sur un mécanisme de désérialisation qui peut exécuter du code arbitraire. Le chargeur lit les octets, calcule leur empreinte et refuse une différence avant `joblib.load()`. La désérialisation utilise `io.BytesIO(model_bytes)` : ce sont exactement les octets contrôlés qui sont chargés, sans seconde lecture du fichier entre contrôle et utilisation.

La correspondance SHA-256 établit l'intégrité vis-à-vis de la référence, pas une preuve absolue d'innocuité. L'artefact, le code du chargeur et l'empreinte de référence doivent provenir du dépôt de confiance. Ne jamais remplacer l'empreinte pour faire accepter un fichier inconnu.

Vérification manuelle depuis la racine :

```powershell
Get-FileHash -Path ai/models/password_strength_rf.joblib -Algorithm SHA256
```

### 6.2. Cycle de chargement et cache

```mermaid
flowchart TD
    A[get_model_and_config] --> B[Acquérir le verrou]
    B --> C{Cache rempli ?}
    C -- Oui --> H[Retourner le modèle et la configuration]
    C -- Non --> D[Lire et valider le JSON]
    D --> E[Vérifier SHA-256 des octets]
    E --> F[Désérialiser et valider le modèle]
    F --> G[Mettre le couple modèle configuration en cache]
    G --> H
    D -- Erreur --> I[EvaluationUnavailableError]
    E -- Erreur --> I
    F -- Erreur --> I
```

`get_model_and_config()` utilise le verrou `threading.Lock` et le cache `_loaded`. Le cache est initialement vide ; il n'est alimenté qu'après un chargement et une validation réussis. Les appels suivants obtiennent les mêmes objets. Le verrou garantit l'absence de chargements concurrents redondants et est libéré même en cas d'exception.

Un échec ne remplit pas le cache. Un appel ultérieur peut réessayer. Chaque processus Python dispose de son propre cache ; le verrou ne synchronise pas plusieurs processus. En fonctionnement normal, aucun chargement n'est déclenché par le simple import du service ni par une ouverture GET du formulaire (ce dernier point doit aussi être garanti par les routes de la phase 4.2).

Le couple modèle/configuration est interne et doit être traité en lecture seule par les appelants : il ne s'agit pas d'une structure rendue immuable par Python. Aucun mot de passe, résultat ou vecteur de caractéristiques n'est ajouté à ce cache. Un changement d'artefact sur disque ne remplace pas automatiquement un modèle déjà chargé ; redémarrer le processus après une mise à jour autorisée et revalider les artefacts.

### 6.3. Contrôles de compatibilité

Avant désérialisation, `_validate_config()` contrôle la structure du JSON, les noms et versions du modèle, la version de scikit-learn, les neuf colonnes distinctes, les classes, le seuil, la prudence et la longueur maximale. Les valeurs de référence utilisées pour ces contrôles ne remplacent pas les paramètres d'inférence, qui sont lus dans le JSON.

Pendant la désérialisation, `InconsistentVersionWarning` est traité comme une erreur. Après celle-ci, `_validate_model()` contrôle le type `RandomForestClassifier`, l'état entraîné (`check_is_fitted`), le nombre de sorties, `n_features_in_`, l'ordre de `feature_names_in_` et `classes_`. Une chaîne synthétique fixe permet de contrôler les noms et l'ordre produits par `extract_features`. Les classes sont comparées avec celles du pipeline et avec les clés du contrat web ; la correspondance des libellés web est définie dans `contracts.py` et couverte par les tests.

## 7. Exécution de l'inférence

```text
Mot de passe original
  → evaluate_password (validation)
  → get_model_and_config (artefacts validés)
  → evaluer_mot_de_passe
      → extract_features (9 caractéristiques)
      → DataFrame dans l'ordre de la configuration
      → Random Forest.predict_proba
      → seuil Fort + prudence activée
      → classe, niveau et recommandations originales
  → adaptation au contrat web
```

Le service appelle le pipeline existant sans modifier la chaîne :

```python
result = pipeline(
    password,
    modele=model,
    colonnes=config["features"],
    seuil=config["threshold_strong"],
    avec_controle=config["use_safety_control"],
)
```

`predire_avec_seuil()` choisit la classe la plus probable. Si cette classe est Fort et que sa probabilité est strictement inférieure à `threshold_strong` (0,50), le pipeline choisit la meilleure des deux autres classes. Il ne s'agit pas d'un seuil imposé à toutes les classes.

`predire_prudemment()` contient le contrôle supplémentaire des motifs prévisibles. Il est désormais **activé dans la configuration finale** (`true`), par décision explicite de la responsable de la phase 4.1. Cette décision doit être synchronisée avec le binôme. Le service transmet explicitement cette valeur depuis le JSON, sans s'appuyer sur la valeur par défaut de `evaluer_mot_de_passe`. Le chargeur doit exiger `config.get("use_safety_control") is True` et refuser une valeur absente, `false` ou de type incorrect.

Le contrôle intervient après l'application du seuil Fort. Il ne modifie que les prédictions encore classées Fort :

| Condition | Effet sur une prédiction Fort |
|---|---|
| `max_repetition >= 4` | Faible (risque élevé) |
| `unique_ratio <= 0.40` et `length >= 8` | Faible (risque élevé) |
| `has_sequence == 1`, `digit_count >= 4` et `character_types <= 2` | Faible (risque élevé) |
| `has_sequence == 1` et `digit_count >= 4`, sans risque élevé | Moyen (risque modéré) |
| Aucune condition précédente | Fort conservé |

Les prédictions Faible et Moyen issues du seuil ne sont pas modifiées. Le risque élevé est traité en priorité. Les recommandations originales restent fondées sur les caractéristiques, indépendamment de la classe. Le binaire Random Forest, l'extracteur et les règles de prédiction/recommandation existantes restent inchangés ; seule leur configuration d'exécution évolue. Il n'y a ni réentraînement ni nouvelle règle ajoutée dans Flask.

## 8. Contrat public du service

```python
def evaluate_password(password: str) -> dict:
```

Entrée : chaîne non vide de 1 à 72 points de code. Une chaîne constituée d'espaces est acceptée par le service. Aucun `strip`, changement de casse, troncature ni normalisation Unicode n'est appliqué à l'entrée par le service. Les entrées non textuelles, vides ou trop longues sont rejetées avant le chargement.

Sortie originale du pipeline (exemple de structure) :

```json
{"classe": 1, "niveau": "Moyen", "recommandations": ["Privilégiez un mot de passe plus long."]}
```

Sortie du service :

```json
{"strength": "medium", "recommendations": ["Privilégiez un mot de passe plus long."]}
```

| Classe IA | Niveau IA | `strength` |
|---:|---|---|
| 0 | Faible | `weak` |
| 1 | Moyen | `medium` |
| 2 | Fort | `strong` |

`_adapt_ai_result()` exige les trois clés exactes du pipeline, une classe entière connue, un niveau cohérent avec la configuration et une liste non vide de recommandations autorisées. Il retourne exclusivement `strength` et `recommendations`, avec une nouvelle liste préservant l'ordre original. Aucune probabilité, caractéristique ou donnée saisie ne fait partie de la sortie.

### 8.1. Catalogue des recommandations

Le catalogue fixe de `contracts.py` contient exactement les cinq chaînes suivantes. Les conditions sont celles de `inference.py`, non des règles ajoutées par Flask.

| Recommandation | Condition d'origine |
|---|---|
| Privilégiez un mot de passe plus long. | Longueur inférieure à 12. |
| Évitez les répétitions de caractères. | `max_repetition` supérieur ou égal à 3. |
| Évitez les séquences prévisibles. | `has_sequence` vrai. |
| Variez les caractères sans utiliser de motifs prévisibles. | `character_types` inférieur ou égal à 2. |
| Utilisez un mot de passe unique pour chaque compte. | Aucune des recommandations précédentes ne s'applique. |

Le catalogue est indépendant de la classe. Le validateur partagé accepte historiquement une liste vide, mais le service réel la refuse puisque le pipeline retourne toujours au moins une recommandation. Une sortie inattendue est rejetée entièrement, sans inventer, réordonner ou filtrer silencieusement les recommandations.

### 8.2. Compatibilité transitoire

`is_evaluation_simulated()` retourne systématiquement `False` et `recommendations_are_approved` est réexporté par `services.py` pour les anciennes routes. Ces interfaces n'introduisent aucun mode fictif. Les anciennes variables de simulation ne contrôlent plus l'inférence. La suppression de ces compatibilités doit être coordonnée après l'adaptation des routes (import direct depuis `contracts.py`) et la fusion.

## 9. Gestion des erreurs

| Situation | Exception publique | HTTP attendu après intégration des routes |
|---|---|---:|
| Entrée non textuelle, vide ou trop longue | `ValueError` | 400 (validation du formulaire avant le service) |
| Modèle ou configuration indisponible, corrompu ou incompatible | `EvaluationUnavailableError` | 503 |
| Erreur interne inattendue du chargeur | `RuntimeError` | 500 |
| Erreur d'import/inférence après chargement, résultat non conforme | `RuntimeError` | 500 |
| Évaluation réussie | Aucune | 200 |

Les messages publics du service sont génériques : « Le service d'évaluation est actuellement indisponible. » et « Une erreur interne est survenue pendant l'évaluation. » L'exception originale n'est pas propagée par le service ; les nouvelles exceptions sont levées hors des blocs `except`, avec `from None`. Il n'existe aucun résultat fictif de secours. La route est responsable de la réponse HTTP et du message affiché.

## 10. Confidentialité et limites des garanties

Les mots de passe soumis à l'évaluation sont distincts des mots de passe de connexion. Le service d'inférence n'a pas besoin de stockage ni d'accès à la base de données. Il ne persiste ni l'entrée, ni son empreinte, ni ses caractéristiques, ni son résultat. Il ne journalise pas les données ou les détails des exceptions. Les recommandations sont des chaînes statiques autorisées, jamais une reproduction dynamique de l'entrée.

Le mot de passe et les caractéristiques sont nécessairement manipulés temporairement en mémoire pendant le calcul. Python ne garantit pas l'effacement sécurisé de cette mémoire. Les tracebacks avec capture des variables locales, débogueurs, outils de télémétrie et journaux HTTP doivent être configurés pour ne pas exposer les entrées. Le lanceur local doit rester sans débogueur conformément au contrat commun. Le cache ne contient que les artefacts IA et ne doit jamais recevoir des données d'évaluation.

L'authentification, le MFA, le RBAC, le CSRF et la limitation de requêtes ne sont pas modifiés par cette phase. Le service n'assure pas lui-même ces protections HTTP : elles restent sous la responsabilité de Flask et des routes. Les garanties de bout en bout (sessions, navigateur, réponses, logs, stockage) doivent être revalidées après fusion.

Les tests de confidentialité contrôlent les surfaces observables couvertes par leurs assertions ; ils ne constituent pas une preuve formelle d'absence de toute fuite, notamment via des extensions natives ou une instrumentation externe. Les tests utilisent uniquement des chaînes synthétiques.

## 11. Stratégie et exécution des tests

Les références communes comprennent 15 cas synthétiques couvrant notamment les répétitions, les séquences, les espaces, l'Unicode, les emojis et la longueur maximale. Avec la prudence désactivée, la répartition historique était de 5 Faible, 3 Moyen et 7 Fort. Avec la prudence activée, la répartition attendue est de 6 Faible, 3 Moyen et 6 Fort (le cas `max_length`, constitué de quatre caractères répétés sur 72 positions, devrait passer de Fort à Faible). Cette prévision doit être confirmée en exécutant le générateur et les tests avec le véritable artefact.

Conserver les quinze entrées et leurs identifiants. Après modification du JSON et du chargeur, régénérer `ai_reference.json` avec `generate_ai_reference.py` sécurisé (empreinte SHA-256 vérifiée avant toute désérialisation des mêmes octets), directement depuis le pipeline original. La parité compare exactement les classes et les listes de recommandations, y compris leur ordre. Ne jamais régénérer les références depuis l'adaptateur web ni les modifier manuellement pour faire réussir un test. Vérifier le diff et les métadonnées, notamment `use_safety_control: true`, et transmettre les nouvelles références au binôme.

| Suite | Nombre prévu | Couverture |
|---|---:|---|
| `test_ai_contracts.py` | 14 | Contrats, catalogue et fixtures communes. |
| `test_evaluation.py` | 47 | Service réel, entrées, adaptation, erreurs, confidentialité ; doublures isolées pour les cas d'erreur. |
| `test_ai_inference.py` | 51 | Intégrité, chargement unique, concurrence, compatibilité, parité, non-persistance et contrôle de prudence. |
| Total du périmètre IA | 112 | Ensemble des trois suites (les vérifications de parité se recouvrent volontairement). |

Les 50 cas initiaux de `test_ai_inference.py` se répartissent en 15 références individuelles, 12 configurations invalides, 7 métadonnées incompatibles, 5 artefacts absents/altérés, 3 échecs de désérialisation/validation, 3 scénarios de confidentialité, 3 tests de chargement/cache, 1 contrôle SHA-256 et 1 contrôle des métadonnées réelles. Un 51e cas vérifie le déclassement du mot de passe synthétique `"X7! " * 18` (Fort sans prudence, Faible avec prudence), les recommandations inchangées et la parité du service avec la prédiction prudente. Les tests de configuration doivent désormais refuser `false` et les valeurs non booléennes.

Les tests de confidentialité du nouveau fichier contrôlent l'absence de SQL, les snapshots SQLite et de session, les écritures de fichiers Python usuelles et le répertoire temporaire, les logs capturés, stdout/stderr et la sortie ou exception. Ils recherchent le marqueur synthétique et ses empreintes SHA-256/SHA-512. Ils vérifient aussi la conservation du cache et de sa configuration. Le modèle est préchargé pour isoler le service d'inférence dans ces trois tests ; les erreurs d'artefacts au premier chargement sont couvertes séparément.

Depuis la racine du dépôt :

```powershell
cd web
# Uniquement après sécurisation du générateur et activation dans le JSON/chargeur :
.\.venv\Scripts\python.exe tests/generate_ai_reference.py
.\.venv\Scripts\python.exe -m pytest tests/test_ai_inference.py::test_safety_control_downgrades_predictable_password -v
.\.venv\Scripts\python.exe -m pytest tests/test_ai_inference.py -v
.\.venv\Scripts\python.exe -m pytest tests/test_ai_inference.py tests/test_evaluation.py tests/test_ai_contracts.py -q
.\.venv\Scripts\python.exe -m pytest tests -q --tb=short
.\.venv\Scripts\python.exe -m pip check
cd ..
```

### 11.1. Historique des résultats et validation restante

| Jalon | Résultats |
|---|---|
| 4.1.1 | 14 tests des contrats réussis ; suite complète : 518 réussis en 70,33 s ; `pip check` sans conflit ; six versions d'inférence conformes et absence de zxcvbn. |
| 4.1.2 à 4.1.4 | Validations locales confirmées par la responsable, notamment le chargement réel, la concurrence et les contrôles de compatibilité ; chiffres détaillés non retransmis. |
| 4.1.6 | Suite complète : 520 réussis, 20 échoués sur 540 en 104,83 s ; aucun conflit de dépendances. Les échecs signalés ne concernent pas les suites du service IA ni des contrats. |
| 4.1.7 | 50 cas ajoutés ; cible du périmètre IA : 111 réussis. Cible globale avant fusion, si les mêmes 20 échecs subsistent : 570 réussis / 20 échoués sur 590. **Résultats effectifs à consigner à partir de la dernière sortie pytest.** |
| Activation de la prudence | Cible : 112 tests IA réussis (51 + 47 + 14) ; références régénérées avec `true` et trois classes couvertes. Si le nombre de tests hors périmètre demeure inchangé, suite globale attendue de 591 cas. Résultats effectifs à consigner après exécution ; aucun nouveau résultat mesuré n’est affirmé ici. |
| 4.3 | Recette après fusion : tous les tests doivent réussir ; parité et confidentialité avec le véritable service à confirmer. |

Les 20 échecs rapportés en 4.1.6 se répartissent entre `test_evaluation_routes.py` (14), `test_evaluation_privacy.py` (2) et `test_local_csrf_integration.py` (4). Les assertions héritées du simulateur concernent les classifications imposées, les configurations artificiellement indisponibles, les anciennes mentions de simulation et une recommandation historique hors catalogue. Ces tests doivent être adaptés par la phase 4.2 sans supprimer les assertions de sécurité. Leur résolution n'est pas attestée par la présente documentation.

## 12. Limites du modèle et maintenance

La robustesse retournée est une estimation, pas une garantie de résistance aux attaques. La parité des références prouve la fidélité de l'intégration sur les cas testés, non la qualité universelle des prédictions. Le JSON d'origine indique sur le jeu de test une accuracy de 68,59 %, un F1 macro de 65,08 %, un rappel de la classe faible de 55,42 %, et un taux d'erreurs critiques de 12,77 % (53 cas). Ces métriques d'entraînement/évaluation sont historiques et correspondent à la configuration antérieure avec prudence désactivée ; elles ne sont pas recalculées par Flask et ne décrivent pas les performances de la configuration finale avec prudence activée. Pour mesurer l'effet de cette évolution, comparer les deux configurations sur le même jeu de test initial, sans réentraînement, en recalculant notamment le F1 macro et les erreurs critiques. Les 15 cas synthétiques ne suffisent pas à établir un gain scientifique. Ne pas modifier rétroactivement les rapports ni les métriques historiques.

En cas d'indisponibilité, vérifier les chemins, l'empreinte, le JSON, les versions de dépendances et les tests du chargeur. Utiliser exclusivement des données synthétiques pour le diagnostic. Ne pas journaliser les mots de passe, réentraîner le modèle, activer un fallback simulé, ni contourner les contrôles d'intégrité. Toute évolution du modèle, des paramètres ou des contrats doit être coordonnée, versionnée et accompagnée de nouvelles validations.

## 13. Récapitulatif des étapes et transmission

| Étape | Livrable |
|---|---|
| 4.1.1 | Dépendances web et inférence vérifiées. |
| 4.1.2 | Importation du pipeline depuis Flask et compatibilité des anciens imports. |
| 4.1.3 | Chargeur paresseux, verrou, empreinte et cache. |
| 4.1.4 | Validation de la configuration et des métadonnées. |
| 4.1.5 | Service réel, adaptation des classes et recommandations. |
| 4.1.6 | Erreurs génériques et validation stricte de la sortie. |
| 4.1.7 | Tests permanents du chargeur, de parité et de non-persistance. |
| 4.1.8 | Présent document. |

Après activation, redémarrer tous les processus Flask afin de relire le JSON mis en cache. Vérifier la parité, les erreurs et la non-persistance ; coordonner le changement des références et des contrats avec le binôme.

Avant la phase 4.3, pousser les commits de `feat/ai-model`, transmettre le bilan réel de pytest au binôme et vérifier que les fichiers communs et ceux de la phase 4.2 n'ont pas été modifiés unilatéralement. La documentation est prête pour relecture ; la clôture individuelle dépend de la validation des résultats 4.1.7 et du commit de documentation. La fusion et la clôture globale du mini-projet restent des étapes distinctes.
