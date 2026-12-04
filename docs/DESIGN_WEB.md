# Charte graphique et composants web

## Identité

SécuLog adopte un thème clair, professionnel et épuré, avec une typographie sans serif système (`system-ui`, Segoe UI, etc.), des surfaces blanches, des bordures légères et un espacement généreux. Aucune police externe n'est requise. La charte est centralisée dans `app/static/css/main.css`.

| Token | Valeur | Usage |
|---|---|---|
| --color-primary | #1D4ED8 | Actions principales |
| --color-primary-hover | #1E40AF | Survol |
| --color-primary-soft | #EFF6FF | Fonds des liens actifs et icônes |
| --color-heading | #173B75 | Titres des modules |
| --shadow-card | 0 4px 18px rgb(15 23 42 / 5%) | Ombre commune |
| --color-text | #0F172A | Texte |
| --color-muted | #64748B | Texte secondaire |
| --color-background | #F8FAFC | Fond |
| --color-surface | #FFFFFF | Cartes |
| --color-border | #E2E8F0 | Bordures |
| --color-danger | #DC2626 | Erreurs / faible |
| --color-warning | #B45309 | Moyen |
| --color-success | #15803D | Fort / succès |
| --radius-sm / md / lg | 8 / 12 / 18 px | Arrondis |

Les niveaux doivent être identifiables par un texte explicite, pas seulement par leur couleur : Faible, Moyen, Fort.

## Templates

`base.html` inclut `components/navbar.html`, `alerts.html`, `footer.html`, Bootstrap local, main.css et main.js. Les blocs disponibles sont `title`, `styles`, `main_class`, `content`, `scripts`.

```html
{% extends "base.html" %}
{% block title %}Mon module — SécuLog{% endblock %}
{% block content %}
<section class="auth-container">
    <div class="app-card">
        <h1>Mon titre</h1>
    </div>
</section>
{% endblock %}
```

Les fragments `nav_auth.html` et `nav_evaluation.html` appartiennent à leurs lots respectifs. Ne référencer que des routes disponibles, via url_for. Les liens visibles selon le rôle ne remplacent pas le contrôle serveur.

## Composants et conventions

| Classe | Utilité |
|---|---|
| app-card | Carte principale |
| auth-container | Conteneur auth/MFA (460 px max) |
| evaluation-container | Conteneur évaluation (760 px max) |
| page-header | Titre et description |
| btn btn-primary | Bouton principal |
| btn btn-outline-secondary | Bouton secondaire |
| form-control / form-label | Champs et labels |
| field-error | Erreurs de validation |
| strength-label strength-weak | Faible |
| strength-label strength-medium | Moyen |
| strength-label strength-strong | Fort |
| text-muted | Texte secondaire |

La macro `components/forms.html::render_field(field, autocomplete="off", reveal=false)` rend les labels, champs et erreurs. Utiliser `PasswordField` pour ne pas réafficher une valeur sensible, et `form.hidden_tag()` pour le jeton CSRF.

```html
{% from "components/forms.html" import render_field %}
<form method="post">
    {{ form.hidden_tag() }}
    {{ render_field(form.username, "username") }}
    {{ render_field(form.password, "current-password", true) }}
    <button class="btn btn-primary" type="submit">Continuer</button>
</form>
```

Pour l'inscription, utiliser `new-password` ; pour l'évaluation, éviter l'autocomplétion des identifiants (elle n'est pas totalement contrôlable selon le navigateur). `main.js` gère l'affichage/masquage des champs équipés de `data-password-toggle`, sans conserver leur valeur. Les messages flash acceptent success, danger, warning, info ; ne jamais y placer des secrets.

## Ressources locales et responsive

Bootstrap CSS est conservé dans `static/vendor/bootstrap/` avec sa licence (version proposée durant l'initialisation : 5.3.9 ; vérifier le fichier réellement installé). Aucun JS Bootstrap n'est requis par le socle. Ne pas charger de CDN, styles inline ou scripts inline : la CSP les bloque. Les styles spécifiques utilisent profile.css, evaluation.css et admin.css. Les composants auth/MFA partagent main.css. Préserver les conditions de visibilité RBAC, le formulaire POST de déconnexion et le CSRF.

Tester à 375, 768 et 1440 px, au clavier (focus visible), avec labels et messages d'erreur compréhensibles ; vérifier l'absence de débordement et les erreurs CSP dans la console. L'accueil précise que l'évaluation est simulée à l'étape 03 ; le modèle Random Forest réel est réservé à l'étape 04.


## Harmonisation après fusion (3.3.7)

- Navigation : mêmes classes pour les liens Accueil, Évaluation, Administration et Mon profil. `aria-current` marque la page ou la section courante ; le texte souligné et le fond bleu clair rendent l'état identifiable sans se fier uniquement à la couleur. Sur mobile, les liens passent à la ligne sans menu dépendant de JavaScript. Les boutons d'inscription, connexion et déconnexion restent visibles selon les conditions existantes.
- Cartes et actions : tokens communs pour les titres, arrondis, ombres, accents et boutons ; le bandeau distinctif du profil et les couleurs de robustesse sont conservés. Les champs et boutons de révélation tiennent ensemble sur petit écran.
- Accessibilité : lien d'évitement vers `main-content` (focus clavier), association des erreurs de champ par `aria-describedby` sans supprimer l'aide existante, repère d'étape MFA, focus visible, transitions réduites si demandé.
- Administration : tableau défilable dans son conteneur, `position: relative` pour y confiner notamment les éléments masqués visuellement, aide au défilement sur petit écran, zone accessible au clavier ; confirmation et annulation restent accessibles et distinctes.
- Aucune modification des validations serveur, des routes, des règles d'accès, des jetons CSRF, du stockage, du JavaScript de confidentialité ou du modèle IA. Aucun CDN, style/script inline dans les templates livrés ni nouvelle dépendance.

### Contrôles à effectuer

Lancer `run_local.py --scenario medium` depuis `web/` et tester 320, 375, 768 et 1440 px dans les outils de développement du navigateur. Vérifier en particulier la navigation ADMIN, le QR MFA, la saisie de code, le champ d'évaluation, le tableau (défilement uniquement interne), la confirmation (Annuler, Échap), le profil et les erreurs. Tester Tab puis Entrée sur le lien d'évitement, les labels/erreurs, et l'affichage/masquage. Vérifier l'absence d'erreurs CSP dans la console et l'absence de mot de passe évalué réaffiché. Utiliser des données fictives. Voir `RECETTE_FONCTIONNELLE_WEB.md`.


## Clôture de la recette

La recette graphique réelle et les 504 tests ont été confirmés par l’utilisateur le 4 décembre 2026. Les contrôles décrits ci-dessus restent les critères de reproduction pour les futures modifications.
