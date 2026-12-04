# SécuLog — Protection atomique contre le rejeu (tâche 06)

> Document du lot auth/MFA conservé comme historique des tâches. Les nombres de tests intermédiaires et les travaux alors « à réaliser » décrivent la phase d’origine ; les références actuelles sont [Contrats](../CONTRATS_WEB.md), [Sécurité](../SECURITE_WEB.md), [Tests](../TESTS_WEB.md) et [Journal](../JOURNAL_INTEGRATION_WEB.md).

## Objectif

Un pas TOTP de 30 secondes ne peut être accepté qu'une fois par compte,
indépendamment du nombre de navigateurs, de cookies ou de sessions partielles.
Le mécanisme est commun à l'activation initiale et aux connexions suivantes.
Il ne mémorise pas la valeur à six chiffres, qui peut se répéter par hasard
sur des pas différents ou pour des comptes différents.

## Mécanisme existant audité

`web/app/modules/mfa/services.py`, fonction `_complete_totp` :

1. Vérifier le format ASCII de six chiffres, le secret et le code du pas UTC courant.
2. Terminer la transaction de lecture avant de prendre le verrou d'écriture SQLite.
3. Consommer la session PENDING par UPDATE conditionnel (id, compte, empreinte,
   état, révocation, dates et TTL). Exiger exactement une ligne affectée.
4. Recontrôler le pas temporel et l'expiration après acquisition du verrou.
5. Mettre à jour le compte par UPDATE conditionnel : compte actif, état MFA attendu,
   secret inchangé et `mfa_last_used_step IS NULL OR mfa_last_used_step < step`.
   Exiger exactement une ligne affectée. L'activation révoque aussi les autres
   sessions partielles antérieures.
6. Insérer une session AUTHENTICATED (30 minutes, nouvelle empreinte SHA-256),
   puis effectuer un seul commit. En cas d'erreur, rollback de toutes les écritures.
7. Renouveler la session Flask et appeler `login_user` seulement après le commit.

Le verrou SQLite sérialise les écritures; le prédicat SQL et le contrôle de
`rowcount` empêchent une écriture concurrente de réaccepter le même pas.
Une vérification refusée ne doit ni consommer une session partielle encore valide,
ni modifier le pas, ni créer une session complète. Un retour en arrière de
l'horloge ne doit pas abaisser le dernier pas accepté.

## Tests de concurrence et cas limites

`web/tests/test_mfa_replay.py` utilise une base SQLite fichier temporaire propre
à chaque test et le vrai parcours HTTP avec CSRF et Argon2id. Les tests parallèles
utilisent deux clients, deux threads et une barrière placée avant la première
écriture, après validation du code; ils vérifient deux connexions SQLite physiques
distinctes. Aucun UPDATE, commit ou contrôle TOTP n'est simulé. L'horloge est
contrôlée pour éviter les résultats dépendant du temps réel. Les tests de changement
de temps injectent le changement juste après l'UPDATE de la session.

- Deux sessions partielles, même compte et même pas : un seul succès; l'autre
  session peut réussir au pas suivant.
- Deux requêtes avec le même cookie partiel : une seule session complète.
- Deux activations concurrentes : une seule activation et révocation des deux PENDING.
- Deux comptes distincts avec le même code synthétique : deux succès indépendants.
- Retour en arrière de l'horloge : pas inférieur ou égal refusé, pas suivant accepté.
- Erreur après INSERT de la session complète : rollback et nouvelle tentative possible.
- Changement du pas TOTP pendant la première écriture : refus et rollback.
- Expiration du PENDING pendant la première écriture : refus et rollback.

Les données de test sont synthétiques. La base réelle `web/instance/app.sqlite3`
n'est ni utilisée ni modifiée. Aucun changement de schéma ou dépendance nécessaire.

## Exécution et critères de validation

Depuis `web/` :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_mfa_replay.py -v
.\.venv\Scripts\python.exe -m pytest tests -q
```

Objectif : 8 nouveaux tests réussis et aucune régression (190 au total si les
182 tests précédents sont présents). Ces résultats doivent être confirmés dans
l'environnement de développement. Les tests manuels sur deux navigateurs sont
complémentaires mais ne prouvent pas à eux seuls l'atomicité.

## Limites et suite

La vérification actuelle accepte uniquement le pas courant. Les codes déjà
utilisés, incorrects ou expirés partagent un message d'erreur générique.
La limitation des tentatives reste en mémoire pour le mini-projet. Les tests
ne constituent pas un audit exhaustif ni une garantie pour un autre SGBD.
La révocation durable en cas de désactivation administrative et la déconnexion
restent à finaliser dans les tâches suivantes. En cas d'échec d'un test de
concurrence, analyser la transaction avant toute modification des assertions.
