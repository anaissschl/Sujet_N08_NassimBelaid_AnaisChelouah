# Guide d’intégration des lots web

> Rapport historique du lot évaluation/RBAC avant intégration (240 tests). Les indisponibilités, fixtures et étapes de fusion décrites correspondent à cet état antérieur. L’étape 03 intégrée a désormais 504 tests validés et une recette graphique confirmée ; consulter [Bilan](../BILAN_ETAPE_03.md), [Contrats](../CONTRATS_WEB.md), [Tests](../TESTS_WEB.md) et [Journal](../JOURNAL_INTEGRATION_WEB.md) pour l’état actuel.

## Situation de départ

La branche `feat/evaluation-rbac` livre l’évaluation simulée, le RBAC, la consultation administrative, la navigation et l’audit de confidentialité. Les **240 tests** ont réussi. La modification des comptes est raccordée au contrat de révocation et bloquée avec `503` en l’absence du service. L’étape 03 complète demande la validation du lot auth/MFA intégré. Le véritable calcul IA relève de l’étape 04.

À la finalisation, les références locales `feat/auth-mfa` et `origin/feat/auth-mfa` pointaient sur `8f3d8b5`. Elles ne contenaient ni `web/app/security/auth_sessions.py` ni `docs/SESSIONS_LIFECYCLE_WEB.md`. Le contrôle a porté sur les références déjà présentes. Lors de l’intégration, demander ou repérer la révision réelle qui fournit ce service et sa documentation, les parcours dans `web/app/modules/auth/` et `web/app/modules/mfa/`, et le fragment [`nav_auth.html`](../../web/app/templates/components/nav_auth.html). Les dossiers et le fragment existent dans le socle. Les dépendances supplémentaires éventuelles doivent être déterminées à partir de la révision intégrée.

## Révocation et cohérence transactionnelle

Le contrat communiqué prévoit `revoke_user_sessions(user_id)` dans `app.security.auth_sessions`. [`set_user_active_status()`](../../web/app/modules/admin/services.py) appelle cette fonction après l’UPDATE conditionnel et avant son commit lors d’une désactivation. Vérifier la signature et le comportement réels, l’emploi de la même `db.session` et l’absence de commit indépendant. Une erreur doit annuler aussi bien la modification de `is_active` que les écritures de révocation. La réactivation doit permettre une nouvelle authentification tout en maintenant l’invalidation durable des anciennes sessions.

Le chargement du service distingue le module absent d’une dépendance interne défectueuse. Préserver le refus sécurisé jusqu’à validation de l’interopérabilité. Confirmer la prise en charge des sessions partielles et complètes, de la concurrence avec une connexion et des comptes désactivés avant le déploiement du mécanisme.

### Scénarios d’intégration

1. Connecter un même USER dans deux navigateurs et désactiver le compte depuis un ADMIN.
2. Vérifier que les deux sessions refusent les routes privées et perdent les liens protégés.
3. Réactiver le compte. Vérifier que les deux anciennes sessions restent refusées et qu’une nouvelle authentification complète avec MFA réussit.
4. Désactiver un compte en attente de MFA et vérifier l’invalidation de cette session partielle.
5. Faire coïncider une tentative de connexion et une désactivation. Vérifier que la course ne laisse aucune session utilisable après désactivation.
6. Observer les écritures de statut et de révocation à la réussite puis lors d’un échec. Vérifier l’état persistant dans un nouveau contexte.
7. Rejouer le parcours avec un compte désactivé avant l’intégration de la révocation durable, sans réintroduire d’anciennes sessions.

## Permissions, déconnexion et HTTPS

Vérifier l’accord entre le chargeur Flask-Login intégré, la validation de session, les marqueurs partiels et [les décorateurs](RBAC_ET_NAVIGATION.md). Confirmer qu’une identité rejetée par le nouveau chargeur perd les liens à la requête suivante. Tester les destinations du lot auth, la déconnexion POST, la rotation ou la suppression des données de session et l’impossibilité de réutiliser une session déconnectée.

Revoir les assertions liées aux routes disponibles, à la liste des tables si le schéma des sessions évolue et à la barre de navigation. Le test de confidentialité de la barre suppose actuellement l’absence de `csrf_token`. Si le formulaire de déconnexion en contient un, limiter l’assertion au fragment d’évaluation ou vérifier que le jeton légitime n’apparaît que dans le formulaire approprié. Maintenir les assertions sur les secrets MFA et les identifiants sensibles.

La phase 3.3.5 révisée sépare HTTP local (lanceur `run_local.py`, `no-referrer`) et HTTPS futur (`same-origin` pour permettre le Referer requis par Flask-WTF). Le CSRF reste actif dans les deux modes. Le client Flask teste les parcours USER et ADMIN avec les deux schémas, sans certificat. Avant déploiement, effectuer la recette navigateur HTTPS réelle avec un certificat valide, un cookie Secure et un frontal de confiance. Aucun changement des services métier.

## Séquence Git à appliquer lors de l’intégration

1. Vérifier l’état des deux branches et actualiser les références avec l’accord des responsables.
2. Créer une branche d’intégration dédiée à partir de la base commune convenue.
3. Fusionner les lots de manière contrôlée. Traiter les conflits en priorité autour de la factory, du chargeur d’identité et des composants partagés.
4. Vérifier les contrats, le schéma SQLite, les routes et les protections HTTP.
5. Exécuter les suites des deux lots, les scénarios ci-dessus et le contrôle manuel Edge.
6. Valider les résultats en binôme avant la fusion finale.

Cette séquence est une proposition pour la reprise. Les documents de socle à synchroniser ensuite sont `ARCHITECTURE_WEB.md` et `SECURITE_WEB.md` pour l’état des routes et des protections, `CONTRATS_WEB.md` pour le cycle réel des sessions et les réponses HTTP, `DATABASE_WEB.md` si le schéma change, et `TESTS_WEB.md` pour la suite intégrée. Actualiser les vues d’ensemble `README.md`, `web/README.md`, `DEVELOPPEMENT_WEB.md` et `GUIDE_REPRISE_BINOME.md`, qui décrivent pour partie le socle avant les lots. Aligner `INSTALLATION_WEB.md` sur l’environnement réellement retenu. Conserver `DESIGN_WEB.md` pour les conventions partagées.

## Étape 04 · Intégration IA — configuration finale retenue

Le pipeline retenu est la valeur saisie, l’extraction des caractéristiques, le Random Forest entraîné, puis le seuil et le contrôle définis par la configuration. La réponse web expose Faible, Moyen ou Fort et des recommandations approuvées. Les quatre fichiers de référence à confirmer ensemble sont `ai/models/password_strength_rf.joblib`, [model_config.json](../../ai/models/model_config.json), [features.py](../../ai/src/features.py) et [inference.py](../../ai/src/inference.py). Le binaire doit provenir d’une source de confiance. Vérifier son empreinte SHA-256 avant toute désérialisation des mêmes octets. Sa désérialisation et l’intégration sont réservées à l’étape 04. La politique finale active le contrôle de prudence existant ; cette évolution par rapport au socle initial (`false`) doit être synchronisée avec le binôme et validée localement.

| Test futur | Attendu |
|---|---|
| Chargement et versions | Joblib de confiance compatible avec l’environnement. L’export déclare Python 3.14.0 et scikit-learn 1.9.1. Échec lisible sans résultat simulé de secours. |
| Entrée | Exactement les neuf colonnes dans l’ordre configuré, longueur maximale de 72, Unicode et espaces préservés avant extraction |
| Décision | Respect du seuil Fort de 0,50 et de `use_safety_control=true` (obligatoire). Passer explicitement cette valeur à `avec_controle`, dont le défaut est `True`. Le chargeur doit refuser la désactivation. Après application du seuil, la prudence peut déclasser une prédiction Fort en Faible ou Moyen ; les recommandations originales restent inchangées. |
| Adaptation | Conversion de `classe` et `niveau` vers `weak`, `medium` ou `strong`. Transformer `recommandations` en `recommendations` compatible avec le catalogue du backend actif. |
| Erreurs et confidentialité | Réponses génériques en cas d’échec, aucun fallback fictif en fonctionnement final. Valeur, vecteur, DataFrame et probabilités temporaires et exclus du stockage, des journaux, des sessions et des réponses. |

Pour la validation finale, utiliser les 15 références synthétiques régénérées depuis le pipeline original avec prudence activée et conserver les tests de sécurité. Redémarrer Flask après la modification du JSON mis en cache. Les métriques historiques de la configuration sans prudence ne mesurent pas la nouvelle configuration.

Le simulateur doit être désactivé dans le fonctionnement final. Le projet utilise le modèle déjà entraîné. zxcvbn a servi aux pseudo-étiquettes d’entraînement. Pour le périmètre, les compatibilités et les limites scientifiques, consulter [INTEGRATION_IA.md](../INTEGRATION_IA.md).
