# Préparation de l'intégration IA — étape 04

L’étape 03 a été validée localement à 504 tests. Ce document conserve le plan de préparation de l’étape 04 et précise la politique d’inférence finale retenue : contrôle de prudence activé (`true`). Voir [SERVICE_IA.md](integration-ia/SERVICE_IA.md) pour l’implémentation et [CONTRATS_COMMUNS.md](integration-ia/CONTRATS_COMMUNS.md) pour les interfaces partagées. La nouvelle configuration reste à valider par les tests locaux et la recette après fusion.

## Fichiers obligatoires

Avant toute implémentation, demander à l'utilisateur de fournir les quatre fichiers de la version à intégrer et les examiner ensemble :

- `ai/models/password_strength_rf.joblib`
- `ai/models/model_config.json`
- `ai/src/features.py`
- `ai/src/inference.py`

Ces quatre fichiers figurent dans le ZIP initial fourni (les dossiers sont à la racine de cette archive, mais sous ai/ dans le dépôt Git communiqué). Confirmer qu'ils correspondent bien à la version finale lors de l'étape 04. Ne charger un Joblib que s'il provient d'une source de confiance : la désérialisation peut exécuter du code. Vérifier son empreinte SHA-256 de référence avant toute désérialisation, et charger exactement les octets vérifiés. Le modèle n'a pas été désérialisé pour cette documentation.

## Configuration finale retenue (à valider)

| Paramètre | Valeur |
|---|---|
| Modèle / version | Random Forest 1.0 |
| Nombre d'arbres (rapport) | 200 |
| Caractéristiques | 9, ordre défini dans model_config.json |
| Classes | 0 Faible, 1 Moyen, 2 Fort |
| threshold_strong | 0.50 |
| use_safety_control | true (obligatoire) |
| max_input_length | 72 caractères |
| Python à l'export (configuration) | 3.14.0 |
| scikit-learn à l'export (configuration) | 1.9.1 |

La configuration exportée initialement indiquait `use_safety_control=false`. La politique finale active explicitement le mécanisme existant, sans réentraînement ni changement de l’artefact Joblib.

Ordre : length, lowercase_count, uppercase_count, digit_count, special_count, character_types, unique_ratio, max_repetition, has_sequence.

Le Python web utilisé est 3.13.3. La compatibilité des versions de l'environnement d'inférence devra être vérifiée, sans modifier le modèle pour contourner une incompatibilité. Les valeurs du fichier de configuration devront être relues au moment de l'intégration.

## Pipeline impératif

Mot de passe saisi → features.py → Random Forest déjà entraîné → seuil + contrôle de prudence selon configuration → Faible / Moyen / Fort + recommandations.

`inference.py` expose `evaluer_mot_de_passe(password, modele, colonnes, seuil=0.50, avec_controle=True)`. Son argument `avec_controle` est vrai par défaut et la configuration finale fixe `use_safety_control` à `true`. L’appel doit transmettre explicitement la valeur du JSON plutôt que dépendre des défauts. Le chargeur exige un booléen `true`. Après le seuil, la prudence peut déclasser une prédiction Fort en Faible (risque élevé) ou Moyen (risque modéré), sans modifier les recommandations originales. Le service renvoie `classe`, `niveau`, `recommandations`. Il rejette les entrées vides/non textuelles et les longueurs supérieures à 72 caractères. Les recommandations existent déjà dans ce fichier ; ne pas les dupliquer ni recalculer la classification.

Le contrat web prévu est `evaluate_password(password: str) -> dict`, avec `strength` (weak, medium, strong) et `recommendations` (liste de chaînes). Un adaptateur pourra convertir le format existant sans changer l'inférence. Charger le modèle de confiance une fois par processus, contrôler les erreurs de chargement et ne pas retourner de résultats fictifs si le modèle est indisponible.

## Contraintes non négociables

Aucun réentraînement, aucune modification de la logique du modèle, aucune intégration de zxcvbn dans le web. zxcvbn a uniquement servi à la génération des pseudo-étiquettes pendant l'entraînement. Ne pas conserver les valeurs évaluées, leurs hash ni leurs caractéristiques ; ne pas les journaliser, afficher dans les erreurs ou stocker côté navigateur.

## Limites scientifiques

Le rapport d'entraînement fourni indique sur le test final une accuracy de 68,59 %, un F1 macro de 0,6508 et 53 erreurs critiques (12,77 % selon sa métrique : 53 sur 415 mots de passe faibles). Ces résultats historiques correspondent à la configuration antérieure avec prudence désactivée ; ils ne mesurent pas les performances de la configuration finale. Une comparaison sur le même jeu de test, sans réentraînement, est nécessaire pour mesurer son effet. Ces résultats portent sur des pseudo-étiquettes et ne garantissent pas la robustesse réelle. Les résultats de l'application seront présentés comme une estimation expérimentale, pas comme une certification de sécurité. Voir `ai/reports/rapport_entrainement.md`.

## Validation future

Comparer les réponses du web à celles du pipeline original sur des entrées synthétiques, vérifier les trois classes, le seuil, le contrôle de prudence, la limite de longueur, les recommandations et l'absence de conservation des valeurs. Les tests de l'étape 03 ne valident pas cette intégration. Régénérer les 15 références synthétiques originales depuis le pipeline de confiance avec la nouvelle configuration, sans changer les entrées, et tester explicitement un déclassement par prudence. Redémarrer les processus Flask après le changement du JSON.


## Plan de reprise proposé pour l’étape 04

1. Vérifier la branche de référence, le commit de clôture et les 504 tests. Créer une branche dédiée après accord du binôme.
2. Examiner les quatre fichiers IA réels, les dépendances web et IA, ainsi que `modules/evaluation/{services,forms,routes}.py`, `run_local.py`, la configuration et les tests de confidentialité.
3. Vérifier la compatibilité de l'artefact exporté (Python 3.14.0 / scikit-learn 1.9.1 déclarés) avec un environnement d'inférence reproductible ; ne pas réentraîner ni désérialiser un fichier non fiable. Ne pas installer aveuglément toutes les dépendances d'entraînement dans le web.
4. Synchroniser en binôme la décision d’activer obligatoirement `use_safety_control=true` dans `model_config.json`. Le pipeline inclut déjà ce mécanisme ; adapter le chargeur et les tests de configuration, régénérer les références depuis le pipeline original et valider la nouvelle politique sans modifier le modèle. Ne pas dépendre silencieusement du défaut True d’`inference.py`.
5. Intégrer un adaptateur qui appelle la fonction existante et convertit uniquement la sortie attendue. Adapter le catalogue de recommandations au backend réel (les chaînes du simulateur et d'`inference.py` diffèrent). Ne pas accepter arbitrairement toutes les chaînes.
6. Tester parité avec l'inférence originale, trois classes, longueur de 72 caractères Python, Unicode et espaces, erreurs de chargement, absence de résultat fictif en cas d'échec, intégrité des tables, cookies, journaux et réponses. Ne pas réduire les garanties de l'étape 03.
7. Mettre à jour les instructions de lancement et la documentation ; le mode final ne doit plus dépendre de `--scenario`. Les tests existants du simulateur seront traités explicitement, sans suppression aveugle des vérifications de sécurité.

Aucun de ces travaux n'est effectué par la phase 3.3.8. Les rapports scientifiques et l'artefact entraîné sont conservés sans modification.
