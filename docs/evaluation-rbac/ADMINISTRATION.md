# Administration des comptes

Le Blueprint [admin](../../web/app/modules/admin/__init__.py) protège chaque route avec `admin_required`. L’identité doit être pleinement authentifiée, active et de rôle ADMIN. Un USER authentifié qui demande l’URL directement reçoit `403`.

## Consultation

[`list_user_accounts()`](../../web/app/modules/admin/services.py) filtre les comptes sur `role = USER`. SQL produit les compteurs total, actifs et désactivés, indépendamment de la recherche et de la page. La projection ne sélectionne que l’identifiant, le nom, l’adresse électronique, le rôle, l’activité, l’état MFA et la date de création. L’identifiant sert à cibler les actions. La vue ne reçoit aucun objet `User` complet, hash, secret MFA ou compteur de rejeu TOTP.

| Paramètre GET | Traitement |
|---|---|
| `q` | Vide par défaut. Recherche par sous-chaîne sur le nom ou l’adresse, après retrait des espaces aux extrémités. Maximum 100 caractères. SQLAlchemy lie la valeur et traite `%` et `_` comme des caractères littéraux. La comparaison suit les capacités de SQLite, dont les limites Unicode pour la casse. |
| `status` | `all` par défaut, `active` ou `inactive` |
| `page` | `1` par défaut, entier positif sur au plus neuf chiffres ASCII. Une page au-delà des résultats revient à la dernière page. |

Le service charge **10 comptes au maximum par page**, triés par date de création décroissante puis par ID décroissant. Les contrôles et les liens paginés conservent les critères. Une nouvelle recherche repart de la première page. Une base sans USER et une recherche sans résultat ont des messages distincts. Les valeurs de recherche GET peuvent apparaître dans l’historique et les journaux d’accès.

```text
/admin/
/admin/?q=utilisateur&status=active
/admin/?status=inactive&page=2
```

## Formulaires de changement de statut

| Méthode et chemin | Endpoint et effet |
|---|---|
| `GET /admin/` | `admin.index` affiche les statistiques et la liste |
| `GET /admin/users/<int:user_id>/status/confirm` | `admin.confirm_status` affiche la confirmation en lecture seule |
| `POST /admin/users/<int:user_id>/status` | `admin.set_active` valide puis applique l’état explicite |

[`AccountStatusForm`](../../web/app/modules/admin/forms.py) accepte une seule valeur `is_active`, `0` pour désactiver ou `1` pour activer, et un jeton CSRF valide. La cible est identifiée dans le chemin. Le service protège le propre compte de l’acteur et tout compte ADMIN. Il valide l’identifiant et ignore sans écriture une répétition demandant l’état déjà atteint.

Le [template de confirmation](../../web/app/templates/admin/confirm_status.html) présente la cible et l’effet demandé. Le POST exige la confirmation explicite par le bouton de soumission. [admin.js](../../web/app/static/js/admin.js) transforme la confirmation en dialogue natif, gère Échap et le retour du focus et réduit le risque d’envois répétés. La confirmation reste accessible sous forme de page sans JavaScript. Après réussite, la route affiche un message flash et redirige en `303` vers la liste reconstruite avec `url_for` et les critères validés. Une répétition produit un message informatif.

## Transaction et statut du raccordement

```mermaid
flowchart TD
    Auth["ADMIN autorisé et CSRF valide"] --> Target["Valider la cible USER et exclure l’acteur"]
    Target --> Available{"Service de révocation disponible"}
    Available -- Non --> Closed["503, aucune modification"]
    Available -- Oui --> Update["UPDATE conditionnel + auth_epoch dans db.session"]
    Update --> Changed{"Statut modifié"}
    Changed -- Non --> Info["Rollback et retour informatif"]
    Changed -- Oui --> Disable{"Désactivation"}
    Disable -- Oui --> Revoke["revoke_user_sessions dans la même transaction"]
    Disable -- Non --> Commit["Commit unique"]
    Revoke --> Commit
    Update -. "Exception" .-> Rollback["Rollback et erreur générique"]
    Revoke -. "Exception" .-> Rollback
    Commit -. "Exception" .-> Rollback
    Commit --> Redirect["Flash et redirection 303"]
```

Le service `auth_sessions.py` est raccordé. Les changements effectifs incrémentent `auth_epoch` ; les désactivations révoquent toutes les sessions dans la même transaction. En cas d’indisponibilité du service, les mutations restent refusées en 503. Une erreur interne d’import ou de transaction entraîne une réponse générique `500`. La validation renvoie `400` pour des critères incorrects, `403` pour une cible interdite et `404` pour un compte inexistant.

Les tests administratifs conservent les cas de panne simulée ; `test_admin_session_integration.py` vérifie la révocation réelle, les courses et le rollback. Voir [Contrats](../CONTRATS_WEB.md) et [Journal](../JOURNAL_INTEGRATION_WEB.md).


## Création d'un compte ADMIN et recette intégrée (3.3.6)

La commande officielle `python -m flask --app run create-admin` (depuis `web/`, après `init-db`) remplace la promotion manuelle en base pour les nouveaux comptes. Elle crée un compte distinct et exige un mot de passe masqué confirmé. La première connexion impose la configuration MFA ; la création ne fournit aucune session. Aucun changement des permissions ni de la logique de mutation du présent module. Voir [Installation](../INSTALLATION_WEB.md#7-créer-un-administrateur-phase-336) et [Recette fonctionnelle](../RECETTE_FONCTIONNELLE_WEB.md).
