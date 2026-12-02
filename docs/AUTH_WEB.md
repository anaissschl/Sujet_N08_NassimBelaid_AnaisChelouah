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