# Confidentialité et sécurité du lot web

## Deux usages du mot de passe

Le mot de passe **d’authentification** sert à une vérification ultérieure. Le socle prévoit une empreinte Argon2id dans le compte et, pour le MFA, un secret chiffré avec Fernet. Le mot de passe **soumis pour évaluation** sert à un traitement ponctuel, quel que soit le texte saisi. Il ne doit être ni conservé, ni journalisé, ni transformé en empreinte à des fins de stockage.

## Cycle de vie de la valeur évaluée

1. Le navigateur détient la saisie dans le champ de formulaire. L’action Afficher/Masquer change le type du champ. Le POST natif transporte la valeur dans le corps de la requête.
2. Le serveur valide la taille, le CSRF et le quota, puis applique le contrôle d’accès. Flask et WTForms détiennent des références temporaires à la valeur pendant le traitement. La validation accepte au plus 72 caractères Python et préserve Unicode et les espaces.
3. Le service reçoit la valeur en mémoire. Le résultat présenté par la simulation dépend uniquement de sa configuration. Il n’est pas associé à un historique ni à une mesure individualisée.
4. La route projette le résultat sur le niveau et les recommandations approuvées. Les messages d’erreur sont génériques. Le bloc `finally` vide `form.password.data` et `form.password.raw_data` avant le rendu.
5. Jinja produit un formulaire vide. Le script d’évaluation vide et remasque le champ à la sortie et à la restauration de page. Il ne copie pas la valeur dans un stockage, une requête JavaScript ou la console.

## Protections et périmètre

| Protection | Utilité dans cette application |
|---|---|
| RBAC et contrôle du compte actif | Limiter les routes métier à une identité autorisée, y compris lors d’un appel direct |
| CSRF | Exiger un jeton associé à la session pour les opérations POST. Flask-WTF vérifie aussi le référent en HTTPS avec le mode strict. |
| Limiteur et limite de taille | Limiter les soumissions à 30 POST/minute par IP sur l’évaluation. Plafonner le corps à 16 Kio avant un traitement coûteux. |
| CSP, protection du framing, `nosniff` | Restreindre les ressources et l’action du formulaire à l’origine, interdire l’intégration en frame et la détection opportuniste du type |
| `Cache-Control: no-store` | Demander de ne pas conserver la réponse dans un cache HTTP |
| Cookies sécurisés et HSTS | Réduire l’exposition du cookie et renforcer l’usage d’HTTPS. En configuration HTTPS, vérifier `Secure`, `HttpOnly` et `SameSite=Lax`. |
| Projection, catalogue et échappement | Exclure les champs hors contrat et les recommandations non approuvées. Rendre les valeurs avec l’échappement Jinja. |
| Erreurs génériques | Présenter un résultat d’échec sans inclure le corps HTTP, la saisie ou l’exception du service. |
| Transaction administrative | Annuler un changement de statut en cas d’échec et protéger le compte de toute mise à jour partielle. La révocation réelle est intégrée depuis 3.3.4. |

Les mécanismes partagés sont détaillés dans [SECURITE_WEB.md](../SECURITE_WEB.md).

## Preuves et limites

[Les tests de confidentialité](../../web/tests/test_evaluation_privacy.py) observent les instructions et paramètres SQL pendant trois évaluations. SQLite reste identique avant et après les traitements et aucun fichier résiduel n’est trouvé dans le répertoire temporaire isolé. Les tests contrôlent aussi le HTML brut, les réponses d’erreur, leurs en-têtes, la session, le cookie désérialisé et les journaux et sorties du processus capturés. Un service de test renvoie des résultats inattendus et lève des exceptions avec un marqueur synthétique pour vérifier la séparation de ces données du rendu. Les compteurs du limiteur et les écritures d’identité ou de gestion des comptes appartiennent à des mécanismes distincts du traitement du mot de passe évalué.

Une chaîne Python est immuable. Retirer une référence dans le formulaire raccourcit sa durée de vie. Le runtime et les objets de requête peuvent conserver des copies temporaires. Les tests n’établissent aucun effacement physique immédiat. De même, l’historique, les extensions, les outils de développement et les gestionnaires de mots de passe relèvent du navigateur. Les précautions du formulaire et du cache HTTP ne permettent pas de contrôler tous ces comportements.

Les journaux applicatifs testés et les journaux d’accès de la prévisualisation n’établissent pas le comportement d’un reverse proxy ou d’un service de télémétrie. Une valeur placée volontairement dans un GET peut figurer dans le journal d’accès avant que Flask ignore le paramètre. En déploiement, vérifier HTTPS de bout en bout, le format des journaux, l’exclusion des corps, cookies et jetons, et la désactivation du débogueur interactif.

Le correctif 3.3.5 conserve `no-referrer` pour HTTP local et utilise `same-origin` en HTTPS, sans affaiblir CSRF. Le lanceur local n’expose pas le serveur sur le réseau. Les [vérifications d’intégration](GUIDE_INTEGRATION.md) précisent la recette HTTPS à effectuer avant déploiement ; les tests Flask seuls ne valident pas le transport TLS.


La suite intégrée vérifie la stabilité des deux tables `users` et `auth_sessions` lors des évaluations, avec des sessions serveur valides. Les 504 tests locaux sont confirmés ; les limites de navigateur, mémoire et infrastructure restent applicables.
