# Charte graphique et composants web

## Identité

SécuLog adopte un thème clair, professionnel et épuré, avec une typographie sans serif système (`system-ui`, Segoe UI, etc.), des surfaces blanches, des bordures légères et un espacement généreux. Aucune police externe n'est requise. La charte est centralisée dans `app/static/css/main.css`.

| Token | Valeur | Usage |
|---|---|---|
| --color-primary | #1D4ED8 | Actions principales |
| --color-primary-hover | #1E40AF | Survol |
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

Bootstrap CSS est conservé dans `static/vendor/bootstrap/` avec sa licence (version proposée durant l'initialisation : 5.3.9 ; vérifier le fichier réellement installé). Aucun JS Bootstrap n'est requis par le socle. Ne pas charger de CDN, styles inline ou scripts inline : la CSP les bloque. Les styles spécifiques utilisent auth.css, mfa.css, evaluation.css, admin.css et les blocs du template. Préserver les styles communs sans modification concurrente.

Tester à 375, 768 et 1440 px, au clavier (focus visible), avec labels et messages d'erreur compréhensibles ; vérifier l'absence de débordement et les erreurs CSP dans la console. L'accueil actuel présente le projet et les fonctions prévues ; il ne constitue pas encore l'application métier finale.
