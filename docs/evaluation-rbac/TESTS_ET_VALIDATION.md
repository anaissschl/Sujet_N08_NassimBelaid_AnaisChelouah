# Tests et validation

> Rapport historique du lot évaluation/RBAC avant intégration (240 tests). Les indisponibilités, fixtures et étapes de fusion décrites correspondent à cet état antérieur. L’étape 03 intégrée a désormais 504 tests validés et une recette graphique confirmée ; consulter [Bilan](../BILAN_ETAPE_03.md), [Contrats](../CONTRATS_WEB.md), [Tests](../TESTS_WEB.md) et [Journal](../JOURNAL_INTEGRATION_WEB.md) pour l’état actuel.

## Environnement et exécution

Les validations ont utilisé **Python 3.14.0**, **Pytest 9.2.0**, l’environnement `web/.venv` et les dépendances fixées dans [requirements.txt](../../web/requirements.txt). Les fixtures de [conftest.py](../../web/tests/conftest.py) créent une application isolée, des clés et comptes synthétiques et une base SQLite en mémoire. `FlaskLoginClient` initialise les identités des tests de parcours sans simuler un échange MFA complet. Les tests de permissions invalides et de révocation utilisent des mocks ciblés. Les requêtes de lecture et d’écriture du module administratif s’exécutent sur SQLite réelle.

Depuis `web/`, dans un terminal dédié aux tests, empêcher le chargement du `.env` et isoler les réglages de l’évaluation.

```powershell
$env:PYTHON_DOTENV_DISABLED = '1'
$env:FLASK_SKIP_DOTENV = '1'
$env:SECULOG_ENV = 'production'
$env:EVALUATION_MOCK_ENABLED = 'false'
$env:RATELIMIT_STORAGE_URI = 'memory://'

.\.venv\Scripts\python.exe -m pytest tests --collect-only -q
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m pytest tests/test_rbac.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_evaluation.py tests/test_evaluation_routes.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_admin.py tests/test_admin_services.py tests/test_admin_status.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_navigation.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_evaluation_privacy.py -v
.\.venv\Scripts\python.exe -m pytest tests/test_security.py -q
.\.venv\Scripts\python.exe -m pip check
```

Les tests qui exercent le simulateur activent leur scénario dans la configuration de test. Utiliser un autre terminal pour le lancement normal décrit dans la [vue d’ensemble](README.md). Pour la prévisualisation locale, le script établit sa propre configuration isolée.

## Inventaire

Les 29 cas du socle correspondent aux cinq lignes marquées « Socle ». La collecte de Pytest compte les différents paramètres comme des cas distincts.

| Fichier | Objectif | Cas | Fonctionnalités couvertes | Limite |
|---|---|---:|---|---|
| `test_admin.py` | Routes et présentation | 21 | Accès, liste, projection, critères, compteurs, échappement, pagination et erreur SQL | Sans moteur de rendu navigateur |
| `test_admin_services.py` | Service de consultation | 13 | Projection, tri, agrégats, caractères littéraux, filtres, pagination et absence d’autoflush | SQLite isolée, jeu réduit |
| `test_admin_status.py` | Mutations et transaction | 27 | Confirmation, accès, CSRF, validation, PRG, état persistant, ordre d’appel et rollback | Révocation simulée ou absente |
| `test_contracts.py` | Socle · fixtures | 4 | Identités visiteur, USER, ADMIN et refus d’un compte désactivé | Authentification simulée |
| `test_evaluation.py` | Service simulé | 25 | Configuration, catalogue et contrats des trois scénarios | Sans modèle IA |
| `test_evaluation_privacy.py` | Confidentialité et persistance | 17 | SQL, fichiers résiduels, logs, HTML, cookies décodés, contexte et refus | Observations locales, réponses inhabituelles simulées |
| `test_evaluation_routes.py` | Formulaire et parcours HTTP | 48 | Validation, Unicode, quota, CSRF, taille, affichage, recommandations et erreurs | Client Flask et simulation |
| `test_foundation.py` | Socle · factory et schéma | 11 | Extensions, init-db, contraintes, secrets, cookies et isolation des routes | Schéma du socle et HTTPS simulé |
| `test_models.py` | Socle · modèle | 1 | Persistance et valeurs du modèle User | Une table, base en mémoire |
| `test_navigation.py` | Permissions rendues | 19 | Liens absents ou actifs, états MFA, accès direct, inclusion du fragment auth, en-têtes | Fragment auth futur et responsive à valider |
| `test_rbac.py` | Décorateurs et refus | 41 | Visiteur, MFA, compte inactif, rôle inconnu, identités reconnues, POST/CSRF | Identités synthétiques et routes de test |
| `test_security.py` | Socle · protections | 9 | Argon2id, Fernet, CSRF, limitation, en-têtes et erreurs | Pas de proxy ni de déploiement réel |
| `test_templates.py` | Socle · rendu | 4 | Accueil, ressources locales, page d’erreur et CSP | HTML rendu côté serveur |
| **Total** | | **240** | | |

## Matrice de traçabilité

Les noms de fichiers ci-dessous sont relatifs à [web/tests](../../web/tests/). Une validation locale concerne le comportement de ce lot. Une ligne partielle distingue la preuve disponible du scénario qui exige un autre composant.

| Exigence | Fonctionnalité | Tests associés | Statut | Limites et compléments |
|---|---|---|---|---|
| Accès visiteur, identité complète, compte actif ou désactivé | Décorateurs et chargeur Flask-Login | `test_rbac.py`, `test_admin.py`, `test_evaluation_routes.py` | Validé dans le lot | Connexion réelle à intégrer |
| MFA partielle, rôle USER/ADMIN ou inconnu et URL directe | RBAC et refus HTTP | `test_rbac.py`, `test_navigation.py` | Validé dans le lot | Rôle hors contrat et MFA exercés via identités de test |
| Formulaire, 72 caractères Python, Unicode, espaces | POST natif et validation serveur | `test_evaluation_routes.py` | Validé dans le lot | Interaction Edge à vérifier |
| Simulation, trois niveaux, conseils approuvés | Service et rendu serveur | `test_evaluation.py`, `test_evaluation_routes.py` | Validé dans le lot | Exécution du Random Forest hors périmètre |
| Erreurs, résultat malformé et indisponibilité | Filtrage, `500`, `503` et champ vide | `test_evaluation_routes.py`, `test_evaluation_privacy.py` | Validé dans le lot | Les réponses malformées sont simulées |
| Liste des USER, projection et données sensibles | Accès ADMIN, agrégats et colonnes autorisées | `test_admin.py`, `test_admin_services.py` | Validé dans le lot | Contrôle du HTML et du SQL |
| Statistiques, recherche, filtre, pagination, échappement | Critères validés, SQL paramétré et états vides | `test_admin.py`, `test_admin_services.py` | Validé dans le lot | Comparaison Unicode limitée par SQLite |
| Activation, désactivation, cible ADMIN ou propre compte | Validation de l’état et opération conditionnelle | `test_admin_status.py` | Partiel | Contrat de mutation testé avec révocation simulée |
| Confirmation, CSRF, répétition et redirection interne | GET en lecture, POST validé, PRG | `test_admin_status.py` | Validé dans le lot | Focus et touches du dialogue à vérifier dans Edge |
| Atomicité et rollback | Statut visible avant l’unique commit et état inchangé après exception | `test_admin_status.py` | Partiel | Transaction administrative vérifiée. Atomicité des vraies écritures de sessions à intégrer. |
| Révocation absente | Refus sécurisé `503` et absence d’écriture | `test_admin_status.py` | Validé dans le lot | Import interne défaillant également distingué |
| Révocation réelle, sessions partielles et complètes | Invalidation durable et concurrence | Scénarios du [guide d’intégration](GUIDE_INTEGRATION.md) | En attente d’intégration | Service réel absent lors des essais |
| Navigation et état actif | Liens autorisés, `aria-current`, MFA partielle et compte désactivé | `test_navigation.py` | Validé dans le lot | Responsive en navigateur à vérifier |
| Fragment auth et déconnexion | Inclusion commune et futur formulaire POST | `test_navigation.py` | Partiel | Inclusion testée avec fragment de test. Déconnexion réelle à intégrer. |
| Absence de persistance ou d’empreinte évaluée | Lecture SQL, instantané SQLite et répertoire temporaire | `test_evaluation_privacy.py` | Validé dans le lot | Pas d’observation du disque de production |
| Absence de fuite dans les logs, la réponse et la session | Captures, cookie décodé, exception sentinelle | `test_evaluation_privacy.py`, `test_evaluation_routes.py` | Validé dans le lot | Reverse proxy, télémétrie et sessions réelles à vérifier |
| Filtrage et nettoyage | Contexte Jinja projeté, formulaire vide | `test_evaluation_privacy.py`, `test_evaluation_routes.py` | Validé dans le lot | Le runtime peut conserver le corps de la requête en mémoire |
| Stockage JavaScript, restauration, console | Nettoyage ciblé et absence de copie applicative | Audit des scripts, vérification des événements sous Node lors de la phase 3.2.10 | Vérification manuelle nécessaire | Edge, extensions et gestionnaires de mots de passe |
| CSRF, quota et taille globale | Rejets `400`, `429`, `413` | `test_security.py`, `test_evaluation_routes.py`, `test_evaluation_privacy.py`, `test_admin_status.py` | Validé dans le lot | Compatibilité du référent en HTTPS normal à intégrer |
| CSP, `no-store`, cookies, HSTS, anti-framing et erreurs génériques | En-têtes communs et résultats HTTP | `test_security.py`, `test_foundation.py`, `test_navigation.py`, `test_evaluation_privacy.py` | Validé dans le lot | HTTPS de production à vérifier |
| Inférence réelle | Modèle de confiance, seuil, contrôle, catalogue, confidentialité | Scénarios du [guide d’intégration](GUIDE_INTEGRATION.md) | Non applicable à la branche actuelle | Étape 04 |

## Résultats de l’audit de fin de lot

- **240 cas collectés, 240 réussis**, aucun échec ni cas ignoré. Même résultat après inversion de l’ordre des fichiers. `pip check` ne relève aucune dépendance cassée.
- Les contrôles d’isolement et les assertions existantes couvrent les exigences locales. Les écarts restants dépendent des vrais composants de sessions, du déploiement, du navigateur ou de l’IA. L’audit n’a ajouté ni code ni test. L’inversion de l’ordre des fichiers réduit le risque de dépendance cachée à cet ordre, sans couvrir toutes les permutations de cas.
- `coverage` et `pytest-cov` sont absents de l’environnement. L’examen des branches fonctionnelles et d’erreur a été manuel. Aucun pourcentage de couverture n’a été mesuré.
- `node --check` a réussi sur `main.js`, `evaluation.js` et `admin.js`. Ce contrôle de syntaxe est distinct des événements simulés sous Node lors de la phase précédente.
- Un client HTTP avec vérification TLS a confirmé `GET /admin/` à `200`, les compteurs 25/19/6 et l’indisponibilité des mutations. Le POST d’évaluation Moyen a répondu `200` avec un champ vide. Le marqueur était absent de la réponse, du cookie décodé et du journal d’accès capturé de la prévisualisation. Ces essais n’utilisaient pas Edge.

## Prévisualisation facultative

`web/preview.py` est local et exclu de Git. Un clone du dépôt ne le fournit pas. Si le script existe, lancer une commande à la fois depuis `web/`.

```powershell
.\.venv\Scripts\python.exe .\preview.py --role USER --scenario weak
.\.venv\Scripts\python.exe .\preview.py --role USER --scenario medium
.\.venv\Scripts\python.exe .\preview.py --role USER --scenario strong
.\.venv\Scripts\python.exe .\preview.py --role USER --unavailable
.\.venv\Scripts\python.exe .\preview.py --role ADMIN
.\.venv\Scripts\python.exe .\preview.py --role ADMIN --empty-users
```

Ouvrir directement `https://127.0.0.1:5001/evaluation/` dans une nouvelle session privée Edge. Cette navigation établit l’identité synthétique une seule fois pour l’instance. La prévisualisation écoute exclusivement sur `127.0.0.1`, avec TLS local et SQLite en mémoire. Elle n’effectue pas d’authentification MFA réelle. À l’arrêt avec `Ctrl+C`, les données synthétiques disparaissent. Utiliser une nouvelle session privée pour le rôle suivant. Le simulateur et l’identité de démonstration sont réservés à cet environnement.

### Checklist Edge à exécuter

- **Évaluation.** Vérifier les trois niveaux, conseils, avis de simulation et mode indisponible. Tester une valeur vide, une valeur de plus de 72 caractères et une saisie synthétique Unicode avec espaces. Contrôler Afficher/Masquer, l’état de chargement, la double soumission, le focus, le défilement et le mouvement réduit.
- **Administration.** Inspecter les compteurs, la recherche, le filtre, la pagination et l’état sans comptes. Vérifier des comptes actifs, désactivés, avec et sans MFA. Le changement de statut reste indisponible jusqu’au raccordement réel. Une fois intégré, tester confirmation, annulation, Échap, focus et mise à jour de la liste.
- **Navigation.** Comparer USER et ADMIN, tester l’accès direct et l’indication de la page courante. À 375, 768 et 1440 px, vérifier le retour à la ligne, la largeur des liens, le focus et le défilement du tableau. Répéter une navigation sans JavaScript.
- **Confidentialité.** Utiliser un marqueur fictif. Dans Network, vérifier le POST et l’absence de la valeur dans l’URL, la réponse et les en-têtes. Contrôler `no-store`, le champ vide, les cookies, la console, les stockages et l’absence de requête externe. Tester retour arrière et rafraîchissement. Le corps du POST est visible dans les outils de développement et peut rester dans leur historique local.

La validation commune ajoutera les parcours réels de connexion, MFA, déconnexion, révocation, HTTPS/CSRF et les essais IA de l’étape 04. Les scénarios sont détaillés dans le [guide d’intégration](GUIDE_INTEGRATION.md).
