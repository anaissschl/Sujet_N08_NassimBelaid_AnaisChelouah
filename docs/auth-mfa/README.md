# SécuLog — Authentification et MFA

Documentation du lot initial `feat/auth-mfa`, regroupée après la finalisation de l'étape 03. Les rapports historiques conservent leurs résultats intermédiaires et les décisions de l'époque ; les contrats communs et le journal priment pour l'état intégré. Les documents de sessions incluent les mises à jour de l'intégration.

| Document | Contenu |
|---|---|
| [AUTH_WEB.md](AUTH_WEB.md) | Inscription, connexion et validation des identifiants |
| [MFA_WEB.md](MFA_WEB.md) | Configuration et activation MFA, QR code et secret chiffré |
| [MFA_VERIFICATION_WEB.md](MFA_VERIFICATION_WEB.md) | Vérification des codes TOTP |
| [MFA_REPLAY_WEB.md](MFA_REPLAY_WEB.md) | Protection atomique contre le rejeu |
| [SESSIONS_WEB.md](SESSIONS_WEB.md) | Référence rapide des sessions partielles et complètes |
| [SESSIONS_LIFECYCLE_WEB.md](SESSIONS_LIFECYCLE_WEB.md) | Expiration, rotation, révocation et concurrence administrative |
| [PROFILE_WEB.md](PROFILE_WEB.md) | Profil utilisateur |
| [LOGOUT_WEB.md](LOGOUT_WEB.md) | Déconnexion sécurisée |
| [RATE_LIMIT_WEB.md](RATE_LIMIT_WEB.md) | Limitation des tentatives |
| [AUTH_SECURITY_TESTS_WEB.md](AUTH_SECURITY_TESTS_WEB.md) | Tests fonctionnels et de sécurité du lot initial |

## Références communes de la version intégrée

- [Contrats](../CONTRATS_WEB.md), [sécurité](../SECURITE_WEB.md) et [base de données](../DATABASE_WEB.md).
- [Installation et création ADMIN](../INSTALLATION_WEB.md), [guide de reprise du binôme](../GUIDE_REPRISE_BINOME.md).
- [Tests intégrés](../TESTS_WEB.md), [recette fonctionnelle](../RECETTE_FONCTIONNELLE_WEB.md) et [bilan de l'étape 03](../BILAN_ETAPE_03.md) : 504 tests réussis et recette graphique confirmée par le binôme.
- [Journal d'intégration](../JOURNAL_INTEGRATION_WEB.md) : modifications par commit et justifications.
- [Évaluation et RBAC](../evaluation-rbac/README.md) : documentation du second lot.

Les fichiers sources restent dans `web/app/modules/auth/`, `web/app/modules/mfa/`, `web/app/security/` et les autres dossiers de l'application. Aucun code ni contrat n'est modifié par ce regroupement.
