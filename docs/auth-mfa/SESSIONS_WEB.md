# Sessions d'authentification — référence rapide

| État | Durée absolue | Accès |
|---|---|---|
| PENDING | 5 minutes | Parcours MFA uniquement, pas de page privée |
| AUTHENTICATED | 30 minutes | Selon RBAC, si session valide et compte actif |
| Expiré ou révoqué | Aucun | Nouvelle connexion nécessaire |

Le premier facteur Argon2id retourne une preuve interne du compte et de `auth_epoch`. Une écriture conditionnelle sur le compte crée la session PENDING, puis renouvelle le cookie après commit. Le TOTP valide et non rejoué consomme atomiquement la session partielle et crée un nouveau jeton complet. Les jetons sont générés par `secrets.token_urlsafe(32)` et seules leurs empreintes SHA-256 sont persistées dans `auth_sessions`. Les cookies sont signés ; aucun mot de passe ni secret MFA en clair.

La déconnexion révoque les jetons du navigateur ; la désactivation administrative révoque toutes les sessions du compte dans la même transaction que le changement de statut et la version `auth_epoch`. Une réactivation ne restaure pas les jetons. Les anciennes preuves de mot de passe ne peuvent pas créer de session après un changement de statut.

Pour les détails : [Cycle de vie](SESSIONS_LIFECYCLE_WEB.md), [Contrats](../CONTRATS_WEB.md), [Journal 3.3.4](../JOURNAL_INTEGRATION_WEB.md) et [Tests](../TESTS_WEB.md).
