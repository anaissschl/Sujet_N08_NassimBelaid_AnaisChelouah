# Étape 04 — Contrats communs

## Architecture

Flask et le pipeline IA s'exécutent dans le même processus Python. Le service charge exclusivement les artefacts de confiance dans `ai/models/`, depuis un chemin relatif au fichier source et non au répertoire courant. Chargement paresseux, unique par processus après réussite, protégé contre les chargements concurrents. Pas de cache de mots de passe, caractéristiques ou résultats. Aucun zxcvbn en production, aucun réentraînement.

`model_config.json` fixe le seuil à 0,50, la prudence à `true` (obligatoire), la limite à 72 caractères et l'ordre des neuf caractéristiques. Le service transmet explicitement ces paramètres à `evaluer_mot_de_passe`. Le chargeur refuse une prudence désactivée, absente ou non booléenne. Le modèle et la logique d'inférence restent inchangés ; seules les règles de prudence déjà existantes sont désormais activées. Une correction d'import peut être faite par le membre 1 si nécessaire.

Cette configuration remplace explicitement la configuration historique de la phase 4.0 (`false`). Le changement doit être synchronisé avec les deux branches et validé avant la fusion. Après application, redémarrer les processus Flask pour relire la configuration en cache. Les métriques historiques avec prudence désactivée ne sont pas des métriques de la configuration finale.

## Interfaces stables

- `services.evaluate_password(password: str) -> dict` : renvoie uniquement `strength` (`weak`, `medium`, `strong`) et `recommendations` (liste de chaînes). Conversion 0/1/2 via `contracts.CLASS_TO_STRENGTH`. Le mot de passe n'est jamais tronqué ni normalisé. Rejeter les entrées non textuelles, vides ou de plus de 72 caractères avec ValueError.
- Conserver `services.EvaluationUnavailableError` (même classe) pour une indisponibilité du modèle ou de la configuration ; pas de résultat de secours. La route retourne 503. Une erreur interne inattendue ou une sortie non conforme retourne 500 avec un message générique, sans détail ni journal contenant l'entrée. Une entrée de formulaire invalide retourne 400 avant le service. Les contrôles d'authentification, MFA, RBAC, CSRF et limitation existants sont préservés.
- `contracts.recommendations_are_approved(strength, recommendations)` : catalogue fixe des cinq chaînes originales, indépendant de la classe. Le pipeline réel produit toujours au moins une recommandation ; le validateur web conserve la tolérance historique d'une liste vide. La route ne transmet que les deux clés autorisées au template.
- Pas de vérification du chargement sur GET : formulaire normal à l'ouverture. L'indisponibilité est signalée à la soumission valide, sans message de simulation. Le lanceur local reste sur 127.0.0.1, HTTP de développement, sans débogueur. Aucun mode fictif dans l'application finale.

## Fixtures

`web/tests/generate_ai_reference.py` produit `web/tests/fixtures/ai_reference.json` à partir du pipeline original, uniquement sur des chaînes synthétiques définies dans le script. La sortie ne doit jamais être régénérée à partir de l'adaptateur web. Le fichier est versionné avec le socle. Après activation de la prudence, conserver les 15 entrées et identifiants d’origine, régénérer les sorties avec le pipeline original et la nouvelle configuration, puis contrôler les trois classes et les recommandations. Le générateur doit vérifier l’empreinte SHA-256 de confiance avant de désérialiser les mêmes octets. Le champ `use_safety_control` des références doit être `true` et correspondre au JSON. Ne pas corriger les résultats attendus à la main. Le nouveau fichier doit être synchronisé entre les deux branches ; les résultats de régénération sont à confirmer localement. `ai_reference_cases` expose ces références à pytest. `fake_ai_service` remplace uniquement `routes.evaluate_password`, sans modifier le validateur ni les protections Flask ; le membre 2 peut définir `return_value` ou `side_effect`. Aucune activation automatique du fake. Le service simulé existant reste inchangé pendant 4.0 ; il sera retiré en 4.1. Ne pas ajouter de nouveau simulateur applicatif.

## Responsabilités sans chevauchement

- Membre 1 (`feat/ai-model`) : `services.py`, nouveau `model_loader.py` si utile, imports IA, `test_evaluation.py` et nouveaux tests techniques, `SERVICE_IA.md`. Préserver le nom et le type de l'exception. Ne pas éditer routes/templates ni tests web du membre 2.
- Membre 2 (`feat/ai-web`) : `routes.py`, templates et JS uniquement si nécessaire, `run_local.py`, `.env.example`, `test_evaluation_routes.py`, `test_evaluation_privacy.py`, `test_run_local.py`, `test_local_csrf_integration.py`, `test_admin_session_integration.py`, `EVALUATION_WEB.md`. Importer le validateur de `contracts.py` directement ; utiliser les fixtures communes pour les tests indépendants. Les tests de sécurité ne doivent pas être supprimés ; les anciennes assertions spécifiques au simulateur sont adaptées.
- Communs : `contracts.py`, fixtures, `conftest.py`, dépendances figées et ce document sont stabilisés avant la séparation des branches. Toute évolution de leur contrat est coordonnée, notamment l’activation obligatoire de la prudence et la régénération associée des références. Ne pas fusionner les branches en cours pour débloquer les tests. En 4.3, effectuer les tests de parité et de confidentialité avec le vrai service.

## Confidentialité

Aucune persistance de l'entrée, de son hash ou de ses caractéristiques (base, session, logs, fichiers, navigateur). Pas de journalisation des exceptions contenant potentiellement des données de requête. Ne pas réutiliser des mots de passe réels pour les tests. Les entrées synthétiques versionnées ne sont pas des données utilisateur.

## Dépendances

`web/requirements-inference.txt` est généré à partir de l'environnement temporaire validé en 4.0.A, puis inclus par `web/requirements.txt`. Les versions directes et les dépendances numériques principales sont figées, sans importer les bibliothèques d'entraînement. La version Python réelle et les résultats des tests seront consignés au moment de la validation locale.
