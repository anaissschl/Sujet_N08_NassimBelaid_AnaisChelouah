# Évaluation des mots de passe

Un USER ou un ADMIN actif et pleinement authentifié accède à la page Évaluation. Il saisit une valeur, peut la dévoiler temporairement puis la soumet. En mode simulé, le résultat présente Faible, Moyen ou Fort et les conseils du catalogue. Un avertissement visible identifie la simulation. La simulation sert aux démonstrations et aux tests du parcours.

## Du formulaire au résultat

Le Blueprint [evaluation](../../web/app/modules/evaluation/__init__.py) publie `evaluation.index` pour `GET /evaluation/` et `POST /evaluation/`. Le GET renseigne l’état du simulateur et affiche un formulaire vide. Le POST natif appelle la route avec un jeton CSRF. `PasswordEvaluationForm` utilise `PasswordField`, `InputRequired` et une limite de 72 caractères Python. L’application conserve les espaces significatifs et les caractères Unicode reçus. L’absence de `maxlength` HTML évite qu’un navigateur applique prématurément une limite exprimée en unités UTF-16.

[La route](../../web/app/modules/evaluation/routes.py) applique le RBAC et le quota de **30 POST/minute par IP**. Après validation, elle appelle le service puis construit le contexte du résultat. Jinja utilise trois templates dans [templates/evaluation](../../web/app/templates/evaluation/). `index.html` compose le formulaire et les deux fragments. `_result.html` présente le niveau en texte et sous forme de segments décoratifs. `_recommendations.html` liste les conseils ou indique que la liste est vide.

```mermaid
sequenceDiagram
    participant B as Navigateur
    participant F as Flask, CSRF et RBAC
    participant W as Flask-WTF
    participant S as Service simulé
    participant J as Jinja
    B->>F: POST natif avec valeur et jeton
    F->>F: Taille, CSRF, quota et autorisation
    F->>W: Valider la saisie
    alt Formulaire accepté
        F->>S: evaluate_password avec la valeur
        S-->>F: Résultat du scénario ou exception générique
        F->>F: Valider et projeter le résultat
    else Saisie refusée
        F->>F: Préparer les erreurs de validation
    end
    F->>F: Vider data et raw_data
    F->>J: Contexte prévu pour le rendu
    J-->>B: HTML no-store avec champ vide
```

## Contrat et configuration

[`evaluate_password(password: str) -> dict`](../../web/app/modules/evaluation/services.py) renvoie deux clés. Exemple de structure valide pour le niveau Moyen.

```python
{
    "strength": "medium",
    "recommendations": ["Augmenter la longueur du mot de passe."],
}
```

Les seules classes admises sont `weak`, `medium` et `strong`. Le simulateur choisit la classe configurée et renvoie une copie des conseils de son catalogue. La route accepte une liste vide ou des éléments du catalogue de la classe retenue. Elle filtre les champs supplémentaires et rejette une structure inattendue ou un conseil hors catalogue. Les recommandations approuvées sont rendues avec l’échappement Jinja habituel.

| Paramètre | Valeurs et effet |
|---|---|
| `SECULOG_ENV` | `development` autorise l’activation explicite. `test` exige aussi `TESTING=True`. `production`, valeur par défaut, refuse toute simulation. |
| `EVALUATION_MOCK_ENABLED` | `true` ou `1` pour activer dans un profil autorisé. `false` ou `0` pour désactiver. La valeur par défaut est désactivée. |
| `EVALUATION_MOCK_SCENARIO` | `weak`, `medium` ou `strong`, avec `medium` par défaut. Une autre valeur rend le service indisponible. |

`is_evaluation_simulated()` indique si la configuration autorise le simulateur. Une tentative de calcul avec une configuration indisponible lève `EvaluationUnavailableError`. Aucun résultat fictif de secours n’est présenté en production.

## Interface et retours HTTP

[main.js](../../web/app/static/js/main.js) change le type du champ et le libellé Afficher/Masquer. [evaluation.css](../../web/app/static/css/evaluation.css) masque l’œil natif Edge, définit la mise en page et limite les animations si l’utilisateur préfère les mouvements réduits. [evaluation.js](../../web/app/static/js/evaluation.js) indique le traitement en cours, bloque une nouvelle soumission, déplace le focus et fait défiler vers le résultat lorsque le contexte le permet. Il réinitialise le champ et le bouton à la sortie et lors d’un retour à une page restaurée. Les contrôles restent utilisables avec des labels explicites et sans dépendance externe.

| HTTP | Cas |
|---|---|
| `200` | GET affiché ou POST évalué. Le GET peut signaler une indisponibilité. |
| `400` | Saisie invalide ou CSRF manquant ou invalide |
| `401` / `403` | Authentification ou autorisation refusée selon le [RBAC](RBAC_ET_NAVIGATION.md) |
| `413` / `429` | Requête trop volumineuse ou quota atteint |
| `500` | Résultat malformé ou exception inattendue |
| `503` | POST valide avec service indisponible |

Les résultats appartiennent à la réponse courante. L’application ne publie pas d’historique. Le périmètre des preuves est détaillé dans [Confidentialité et sécurité](CONFIDENTIALITE_ET_SECURITE.md).
