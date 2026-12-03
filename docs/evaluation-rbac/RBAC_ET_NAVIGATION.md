# RBAC et navigation selon les permissions

L’authentification établit l’identité. L’autorisation décide ce que cette identité peut faire. Le contrôle d’accès par rôle, ou RBAC, applique deux profils. USER accède à l’évaluation. ADMIN accède également à la gestion des comptes USER. Un compte désactivé et une session en attente de MFA restent exclus de ces parcours.

## Du compte à la décision

[Flask-Login](../../web/app/extensions.py) utilise `load_user` pour charger un identifiant valide en base. Il renvoie une identité anonyme si le compte manque ou est désactivé. La session partielle prévue par les [contrats](../CONTRATS_WEB.md) est signalée par `pending_user_id` ou `pending_auth_at`. La présence d’un seul marqueur suffit pour refuser un accès privé, même si Flask-Login fournit déjà une identité.

| Fonction dans [permissions.py](../../web/app/security/permissions.py) | Rôle |
|---|---|
| `_authentication_failure` | Vérifie successivement la MFA partielle, l’authentification et l’activité, puis le rôle reconnu |
| `authenticated_required` | Applique ces conditions avant l’appel de la vue |
| `admin_required` | Applique le contrôle précédent, puis exige `current_user.is_admin` |
| `navigation_permissions` | Réutilise les mêmes conditions pour retourner `can_evaluate` et `can_administer` au rendu |

| État | Lien Évaluation | GET/POST Évaluation | Lien Administration | Routes Administration |
|---|---|---|---|---|
| Visiteur | Absent | `401` sur cette branche | Absent | `401` |
| MFA partielle | Absent | `401` | Absent | `401` |
| USER actif et authentifié | Visible | Autorisé | Absent | `403` |
| ADMIN actif et authentifié | Visible | Autorisé | Visible | Autorisé |
| Compte désactivé ou introuvable | Absent | `401` | Absent | `401` |
| Rôle inconnu | Absent | `403` | Absent | `403` |

Les statuts de cette matrice décrivent la décision RBAC. Un POST peut être intercepté plus tôt par CSRF, la taille maximale ou le limiteur. Pour une identité non authentifiée ou inactive, le décorateur délègue au comportement `login_manager.unauthorized()`. Aujourd’hui il donne `401`. Si le lot auth configure une redirection vers sa connexion, la destination et les paramètres de retour devront être validés lors de l’intégration.

## Barre de navigation

[base.html](../../web/app/templates/base.html) inclut [navbar.html](../../web/app/templates/components/navbar.html), qui assemble Accueil, [nav_evaluation.html](../../web/app/templates/components/nav_evaluation.html) et [nav_auth.html](../../web/app/templates/components/nav_auth.html). Le Blueprint d’évaluation enregistre `navigation_permissions` avec `app_context_processor`. Ainsi les templates qui héritent de la base, y compris l’accueil et les pages d’erreur, utilisent les mêmes décisions.

Le fragment du lot évaluation produit les liens avec `url_for` uniquement en cas d’autorisation. La classe active suit le Blueprint courant. `aria-current="page"` désigne l’URL principale d’un module et `aria-current="location"` la section Administration depuis la confirmation. Les critères GET de la liste n’affectent pas cet état. Les ancres et le retour à la ligne Flexbox fonctionnent sans code JavaScript de navigation.

L’absence d’un lien évite une proposition d’action inutile dans l’interface. Les décorateurs portent la décision de sécurité lorsqu’une URL est saisie directement ou qu’une requête est construite hors de l’interface.

Le fragment auth appartient au binôme. Il doit gérer inscription, connexion, MFA, profil et déconnexion. Les assertions concernant le contexte ou le contenu de la barre doivent être revues avec les routes réelles, en particulier le jeton CSRF légitime d’un formulaire POST de déconnexion. Voir le [guide d’intégration](GUIDE_INTEGRATION.md).
