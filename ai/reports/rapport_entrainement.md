# Rapport d'entraînement et d'évaluation du modèle IA

## 1. Objectif

Développer un modèle de Machine Learning permettant
de classer les mots de passe selon trois niveaux :
faible, moyen et fort.

Le modèle a été développé dans le cadre du mini-projet
de Sécurité Logicielle.

## 2. Données utilisées

Le dataset initial contient 669 879 observations.

Un échantillon de 15 000 mots de passe a été réétiqueté
avec zxcvbn, utilisé comme source de pseudo-étiquettes.

Répartition finale :
- Entraînement : 10 332 observations.
- Validation : 2 433 observations.
- Test : 2 235 observations.

La séparation a été effectuée en regroupant les vecteurs
de caractéristiques identiques.

## 3. Caractéristiques

Le modèle exploite neuf caractéristiques numériques :

- length
- lowercase_count
- uppercase_count
- digit_count
- special_count
- character_types
- unique_ratio
- max_repetition
- has_sequence

Les mots de passe bruts ne sont pas fournis directement
au modèle.

## 4. Algorithmes étudiés

- Logistic Regression.
- Decision Tree.
- Random Forest.
- Baseline fondée uniquement sur la longueur.

La sélection et l'optimisation ont été réalisées
sur le jeu de validation.

## 5. Modèle retenu

Algorithme : Random Forest.

Paramètres :
- Nombre d'arbres : 200.
- Minimum d'observations par feuille : 2.
- Poids des classes : {0: 4, 1: 2, 2: 1}.
- Seuil de prédiction forte : 0.5.
- Contrôle de prudence : Désactivé après validation.

## 6. Résultats de validation

| Métrique | Résultat |
|---|---:|
| Accuracy | 65.27 % |
| F1 macro | 0.6094 |
| Rappel faible | 47.22 % |
| Erreurs critiques | 36 |
| Taux critique | 8.72 % |

## 7. Évaluation finale

Le modèle et ses paramètres ont été figés avant
l'évaluation sur le jeu de test.

| Métrique | Résultat |
|---|---:|
| Accuracy | 68.59 % |
| F1 macro | 0.6508 |
| Rappel faible | 55.42 % |
| Erreurs critiques | 53 |
| Taux critique | 12.77 % |

### Rapport de classification

```text
              precision    recall  f1-score   support

      Faible     0.3651    0.5542    0.4402       415
       Moyen     0.7348    0.7406    0.7377       636
        Fort     0.8631    0.7027    0.7747      1184

    accuracy                         0.6859      2235
   macro avg     0.6543    0.6658    0.6508      2235
weighted avg     0.7341    0.6859    0.7020      2235

```

### Matrice de confusion

![Matrice de confusion finale](figures/matrice_confusion_finale.png)

## 8. Tests synthétiques

Cinq exemples synthétiques ont été étudiés.

Le modèle initial classait tous les exemples comme forts.

Le contrôle expérimental a permis :
- De reconnaître une répétition longue comme faible.
- De reconnaître une séquence numérique comme faible.
- De reconnaître une séquence de clavier comme faible.
- De déclasser un mot courant avec chiffres de fort à moyen.
- De conserver la classification forte d'une combinaison diversifiée.

Ces exemples ne constituent pas un test statistique
indépendant représentatif.

## 9. Limites du modèle

Le modèle utilise un ensemble réduit de caractéristiques
et n'analyse pas directement les mots courants.

Il ne reconnaît donc pas toutes les formes de prévisibilité
et peut encore surestimer certains mots de passe.

De plus, les étiquettes d'entraînement ont été produites
à partir de zxcvbn : les performances mesurent principalement
la capacité à reproduire ces pseudo-étiquettes.

Les règles de prudence introduisent également des erreurs
potentielles en déclassant certains mots de passe.

Le modèle doit être considéré comme un prototype
expérimental et non comme une garantie de sécurité.

## 10. Conclusion

Ce travail a permis de comparer plusieurs algorithmes,
d'optimiser Random Forest et d'évaluer ses performances
sur un jeu de test séparé.

Le modèle obtenu peut être intégré dans l'application web
du mini-projet pour fournir une estimation de robustesse
et des recommandations adaptées.

L'application n'utilisera pas zxcvbn lors de l'inférence.

Les mots de passe soumis à l'évaluation ne devront
être ni enregistrés en base de données, ni conservés
dans les journaux ou dans le stockage du navigateur.
