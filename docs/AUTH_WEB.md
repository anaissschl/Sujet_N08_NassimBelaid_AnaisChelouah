# SécuLog — Module d'authentification

## 1. Objectif

Le module auth gère l'inscription, la connexion,
le profil utilisateur et la déconnexion.

Il travaille avec le module MFA pour garantir
une authentification obligatoire à deux facteurs.

## 2. Architecture actuelle

web/app/modules/auth/
- __init__.py : déclaration du Blueprint.
- forms.py : formulaires et validation.
- services.py : logique métier de l'inscription.

## 3. Inscription des utilisateurs

### 3.1. Formulaire

RegistrationForm utilise Flask-WTF et WTForms.

Règles de validation :
- Nom d'utilisateur : 3 à 80 caractères.
- Caractères autorisés : lettres ASCII, chiffres,
  points, tirets et underscores.
- Email valide : 255 caractères maximum.
- Mot de passe : 12 à 128 caractères.
- Confirmation identique au mot de passe.

Les identifiants sont normalisés en minuscules.
Le mot de passe est conservé sans transformation.

### 3.2. Service de création

La fonction register_user(username, email, password)
est disponible dans services.py.

Responsabilités :
- Valider les données côté serveur.
- Normaliser les identifiants.
- Hacher le mot de passe avec Argon2id.
- Imposer le rôle USER.
- Créer un compte actif.
- Initialiser le MFA comme non configuré.
- Enregistrer le compte avec SQLAlchemy.

Aucune authentification automatique n'est réalisée.

### 3.3. Gestion des erreurs

Le service expose les exceptions suivantes :

- RegistrationValidationError : données invalides.
- RegistrationConflict : contrainte d'unicité violée.
- RegistrationPersistenceError : erreur de persistance.

Les contraintes UNIQUE du modèle User empêchent
la création de comptes en double.

En cas d'erreur SQLAlchemy, la transaction
est annulée avec db.session.rollback().

Les détails techniques des exceptions SQL
ne doivent pas être exposés à l'utilisateur.

### 3.4. Sécurité

- Aucun mot de passe enregistré en clair.
- Hachage Argon2id avec sel aléatoire.
- Aucun choix de rôle lors de l'inscription.
- Aucun secret MFA généré à l'inscription.
- Aucune session authentifiée créée.
- MFA obligatoire avant l'accès aux espaces privés.

La protection CSRF, la limitation des requêtes
et l'uniformisation des réponses publiques seront
raccordées lors de l'implémentation de la route HTTP.


### 3.5. Route d'inscription

Endpoint : auth.register

URL : /auth/register

Méthodes : GET et POST.

La route GET affiche le formulaire RegistrationForm.

La route POST valide le formulaire puis appelle
le service register_user().

Protections mises en place :

- Protection CSRF obligatoire.
- Limitation à 5 soumissions par minute et par IP.
- Refus des utilisateurs déjà authentifiés.
- Refus pendant une authentification partielle.
- Rôle USER imposé par le service.
- Réponses publiques identiques pour les doublons
  et les inscriptions réussies.
- Absence d'authentification automatique.
- Gestion générique des erreurs internes.
- Absence de réaffichage des mots de passe.

Après traitement, une redirection HTTP 303 est
effectuée vers l'accueil.

Cette redirection sera adaptée lorsque la route
auth.login sera disponible.

Le template register.html hérite de base.html
et réutilise le composant render_field.

Tests spécifiques :

    python -m pytest tests/test_auth_routes.py -v

La limitation utilise actuellement le stockage
en mémoire, adapté au développement local
monoprocessus.

### 3.6. Interface et navigation

L'interface d'inscription est disponible dans :

- templates/auth/register.html
- templates/components/nav_auth.html

La page hérite de base.html et réutilise la charte
graphique commune ainsi que Bootstrap local.

Le formulaire utilise la macro render_field pour
afficher les champs et leurs erreurs de validation.

Les champs de mot de passe disposent d'un mécanisme
d'affichage et de masquage fourni par main.js.

L'interface présente les contraintes de saisie et
informe l'utilisateur du caractère obligatoire
de l'authentification multifacteur.


### 3.7. Limitation des tentatives d'inscription

La route POST /auth/register est limitée à 5 soumissions par minute et par adresse IP.

La protection repose sur Flask-Limiter et la fonction get_remote_address.

Les requêtes GET ne consomment pas le quota.
Les soumissions valides, invalides ou en double qui atteignent le limiteur sont comptabilisées.

Lorsque la limite est dépassée, le serveur retourne une réponse HTTP 429 accompagnée d'un message générique.

Les en-têtes de limitation permettent notamment d'indiquer le délai avant une nouvelle tentative.

Les compteurs sont indépendants par adresse IP, mais partagés entre les clients utilisant la même adresse IP.

Les en-têtes X-Forwarded-For ne sont pas considérés comme fiables dans la configuration actuelle.

### 3.8. Tests fonctionnels et de sécurité complémentaires

Les tests complémentaires sont regroupés dans :

web/tests/test_auth_security.py

Ils couvrent les scénarios suivants :

- Inscriptions concurrentes avec le même
  nom d'utilisateur.
- Inscriptions concurrentes avec le même email.
- Utilisation d'un sel aléatoire par Argon2id.
- Manipulation des attributs sensibles.
- Falsification des jetons CSRF.
- Inscription pendant une authentification partielle.
- Confidentialité des mots de passe et des hashes.

Les tests de concurrence utilisent deux threads,
des contextes Flask indépendants et une base
SQLite temporaire sur disque.

La synchronisation est réalisée avec threading.Barrier.

Les autres tests utilisent les fixtures communes
et une base SQLite temporaire en mémoire.

Toutes les données utilisées sont synthétiques.

La base de données réelle n'est jamais modifiée.

#### Exécution

Depuis le dossier web :

    .\.venv\Scripts\python.exe -m pytest tests/test_auth_security.py -v

#### Couverture attendue

- Socle commun : 29 tests.
- Formulaire : 14 tests.
- Service : 14 tests.
- Route : 10 tests.
- Interface : 7 tests.
- Limitation des tentatives : 6 tests.
- Sécurité complémentaire : 7 tests.

Total attendu : 87 tests.

Cette suite ne remplace pas un audit de sécurité
complet ni des tests de charge en production.

#### Stockage et limites

Le stockage memory:// est conservé pour le développement local monoprocessus.

Les compteurs ne persistent pas après un redémarrage de l'application.

Un stockage partagé serait nécessaire pour un déploiement multiprocessus en production.

#### Tests

Les tests complémentaires se trouvent dans :

web/tests/test_auth_rate_limit.py

Depuis le dossier web :

    python -m pytest tests/test_auth_rate_limit.py -v

Les protections supplémentaires par compte seront intégrées lors du développement de la connexion et du MFA.

#### Navigation

Le bouton d'inscription est visible uniquement
pour les visiteurs sans authentification partielle.

Les utilisateurs authentifiés et les utilisateurs
en attente de validation MFA ne voient pas ce bouton.

La visibilité des liens ne remplace pas les
vérifications d'autorisation côté serveur.

Les liens vers la connexion, le profil et la
déconnexion seront ajoutés avec leurs routes.

#### Compatibilité et sécurité

- Interface responsive.
- Aucun style ou script inline.
- Aucune ressource externe.
- Protection CSRF conservée.
- Autocomplétion new-password pour les mots de passe.
- Compatibilité avec la politique CSP existante.

#### Tests

Les tests spécifiques de l'interface se trouvent
dans tests/test_auth_ui.py.

Vérifications manuelles recommandées :
- Mobile : 375 px.
- Tablette : 768 px.
- Ordinateur : 1440 px.
- Navigation au clavier.
- Affichage et masquage des mots de passe.
- Absence d'erreurs CSP.

### Gestion des inscriptions en double

Les noms d'utilisateur et les adresses email
doivent être uniques.

Une inscription réussie déclenche une redirection
HTTP 303 et un message de confirmation.

Une inscription en double retourne une réponse
HTTP 409 et un message d'erreur générique.

L'utilisateur reste sur le formulaire d'inscription.

Aucun compte existant ne peut être modifié ou écrasé.

Le message d'erreur ne précise pas quel identifiant
est déjà utilisé.

Cette distinction entre succès et refus constitue
un compromis ergonomique introduisant un risque
résiduel d'énumération des comptes.

La limitation des tentatives reste obligatoire.

## 4. Tests automatisés

Fichiers :
- tests/test_auth_forms.py
- tests/test_auth_services.py

Depuis le dossier web :

    python -m pytest tests/test_auth_forms.py -v
    python -m pytest tests/test_auth_services.py -v
    python -m pytest tests -q

Les tests utilisent des données synthétiques
et une base SQLite temporaire.

## 5. Avancement

- Formulaire d'inscription : implémentation prévue.
- Service de création : implémentation prévue.
- Route d'inscription : à réaliser.
- Interface d'inscription : à réaliser.
- Limitation des tentatives : à réaliser.
- Connexion : à réaliser.
- MFA : à réaliser.
- Gestion des sessions : à réaliser.
- Profil : à réaliser.
- Déconnexion : à réaliser.