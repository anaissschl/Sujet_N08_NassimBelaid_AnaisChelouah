# SécuLog — Recette fonctionnelle et graphique intégrée

## Préparation

Depuis `web/`, dans PowerShell, utiliser les clés existantes, une base de développement initialisée et uniquement des comptes/mots de passe fictifs. Ne pas exposer le serveur HTTP sur le réseau. Ne jamais copier les QR codes MFA, les cookies ou les mots de passe dans une preuve de test.

```powershell
.\.venv\Scripts\python.exe -m flask --app run init-db
.\.venv\Scripts\python.exe -m flask --app run create-admin
.\.venv\Scripts\python.exe run_local.py --scenario medium
```

Créer un ADMIN seulement s'il faut un nouveau compte. Ne pas réutiliser l'email d'un USER existant ; le refus de doublon est normal. Ouvrir http://127.0.0.1:5001 dans des profils navigateur distincts (deux USER et un ADMIN si possible). Les fenêtres privées d'un même navigateur peuvent partager leurs cookies. Chaque connexion à un même compte exige un nouveau code TOTP non encore accepté (attendre la période suivante).

## Vérifications manuelles

Grille de reproduction à renseigner individuellement, sans données sensibles. La réussite de la suite automatisée 3.3.6 a été confirmée ; aucun relevé manuel fonctionnel ligne par ligne n’a été communiqué. Les cases ci-dessous restent donc à renseigner pour une nouvelle recette.

| Nº | Scénario | Attendu | Résultat |
|---|---|---|---|
| 1 | Visiteur : Accueil puis accès direct à `/evaluation/`, `/admin/`, `/auth/profile` | Accueil public, redirection interne vers connexion | À vérifier |
| 2 | Inscrire un USER inédit, puis tenter de réutiliser ses identifiants | Compte USER créé, doublon refusé | À vérifier |
| 3 | Connexion USER, mot de passe incorrect puis correct | Refus générique puis MFA, sans accès privé avant TOTP | À vérifier |
| 4 | Générer le QR, enrôler le MFA, saisir un mauvais code puis un code valide | MFA obligatoire, mauvais code refusé, profil disponible après validation | À vérifier |
| 5 | USER : consulter le profil et tenter `/admin/` | Profil personnel, lien Administration absent, HTTP 403 | À vérifier |
| 6 | USER : soumettre un marqueur fictif en évaluation | Résultat simulé et recommandations, champ vidé, aucune saisie dans la réponse/URL | À vérifier |
| 7 | ADMIN : première connexion via le compte créé par CLI | MFA obligatoire, lien Administration seulement après validation | À vérifier |
| 8 | ADMIN : consultation, recherche, filtre des comptes USER et évaluation | Liste et compteurs cohérents, aucun ADMIN ciblable, évaluation autorisée | À vérifier |
| 9 | Deux connexions USER distinctes (codes TOTP de périodes différentes), puis désactivation par ADMIN | Anciennes sessions privées refusées, ADMIN toujours connecté | À vérifier |
| 10 | Réactivation puis retour sur les deux anciennes sessions | Aucune ancienne session restaurée ; nouvelle connexion avec MFA possible | À vérifier |
| 11 | Déconnexion USER et ADMIN, puis accès privé | Redirection connexion ; anciennes sessions refusées | À vérifier |
| 12 | Rejouer un TOTP déjà accepté | Refus du code ; attendre un nouveau code pour terminer | À vérifier |
| 13 | Relancer successivement avec `--scenario weak`, `medium`, `strong` | Résultats Faible, Moyen, Fort explicitement simulés | À vérifier |
| 14 | Relancer sans `--scenario`, soumettre un mot de passe fictif | Service indisponible, pas de résultat de secours | À vérifier |

Ne pas multiplier les soumissions incorrectes : les quotas sont actifs. Les phases graphiques et responsive restent distinctes. Le futur modèle Random Forest n'est pas exécuté pendant cette recette. Les trois scénarios ne dépendent pas de la robustesse de la valeur saisie.

## Validation automatisée

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_create_admin.py tests/test_local_csrf_integration.py -q
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m pip check
```

Base connue : 483 tests réussis avant 3.3.6. Correctif : 13 nouveaux cas CLI et deux parcours complets paramétrés HTTP/HTTPS simulé ; 498 tests dans la suite de la phase 3.3.6, dont la réussite a été confirmée localement. Les deux tests administratifs CSRF déjà présents utilisent aussi la nouvelle commande. Les tests de concurrence, confidentialité, expiration, anti-rejeu et CSRF antérieurs restent obligatoires. L'HTTPS réel et le déploiement ne sont pas vérifiés par le client Flask.


## Recette visuelle 3.3.7 — validée globalement

Le 4 décembre 2026, l’utilisateur a confirmé la recette graphique réelle et les 504 tests. La matrice ci-dessous sert à la reproduction ; aucune mesure navigateur par écran n’a été fournie.

Démarrer en HTTP local : `python run_local.py --scenario medium` (dans l'environnement `web/.venv`). Utiliser Firefox ou Edge, F12 puis mode responsive.

| Écran | 320/375 px | 768 px | 1440 px | Points de contrôle |
|---|---|---|---|---|
| Accueil visiteur / USER / ADMIN | À vérifier | À vérifier | À vérifier | Liens selon rôle, page courante, simulation annoncée |
| Inscription et connexion | À vérifier | À vérifier | À vérifier | Cartes, labels, erreurs, afficher/masquer |
| Configuration et vérification MFA | À vérifier | À vérifier | À vérifier | QR dans la carte, saisie, annulation POST |
| Profil | À vérifier | À vérifier | À vérifier | Informations longues, dates, actions |
| Évaluation | À vérifier | À vérifier | À vérifier | Champ vide après POST, résultat, recommandations |
| Administration | À vérifier | À vérifier | À vérifier | Compteurs, filtres, tableau défilable sans débordement de page |
| Confirmation administrative | À vérifier | À vérifier | À vérifier | Dialogue, focus, Annuler, Échap, boutons sur mobile |
| Pages d'erreur | À vérifier | À vérifier | À vérifier | Lisibilité et retour à l'accueil |

Clavier : Tab atteint d'abord le lien d'évitement, Entrée déplace le focus au contenu principal. Vérifier la navigation et le tableau au clavier, la préférence de mouvement réduit, puis les formulaires sans JavaScript lorsque pertinent. Vérifier les ressources locales et les erreurs CSP dans la console.

Suite automatisée confirmée : 504 cas réussis, zéro échec. Recette visuelle réelle confirmée globalement. Les tests HTTPS navigateur/déploiement restent distincts.
