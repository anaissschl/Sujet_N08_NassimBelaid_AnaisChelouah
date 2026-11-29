# Rapport d’analyse exploratoire et de préparation des données (EDA)

**Mini-projet :** Conception et développement d’une application web sécurisée pour l’évaluation de la robustesse des mots de passe par intelligence artificielle  
**Périmètre :** Partie IA — étapes 1 à 7 (avant entraînement)  
**Date :** 29 novembre 2026  
**Version :** 1.0  
**Environnement :** Python, Pandas, NumPy, Matplotlib, Seaborn, scikit-learn, zxcvbn, Jupyter Notebook

---

## Résumé

L’objectif de ce travail était d’inspecter, analyser et préparer un ensemble de mots de passe pour construire un modèle de classification en trois niveaux de robustesse (*faible*, *moyen*, *fort*). Le fichier source `data.csv` comporte **669 879 observations** et deux colonnes, `password` et `strength`. Les contrôles réalisés n’ont révélé ni valeurs manquantes, ni doublons, ni étiquettes invalides.

L’exploration a toutefois révélé une **limite majeure : les classes originales sont déterminées exclusivement par la longueur** (1–7 caractères : faible ; 8–13 : moyen ; 14 et plus : fort). Un tel étiquetage ne constitue pas, à lui seul, une mesure satisfaisante de la résistance d’un mot de passe au devinement. Une comparaison exploratoire sur 450 observations avec l’estimateur `zxcvbn` a montré **166 désaccords sur 450 (36,9 %)**. Nous avons donc créé un échantillon de travail de **15 000 observations** et produit des **pseudo-étiquettes** issues de `zxcvbn`.

Neuf caractéristiques numériques ont ensuite été extraites. Enfin, les observations ont été distribuées en ensembles d’entraînement (**10 332**), de validation (**2 433**) et de test (**2 235**) avec séparation par groupes de vecteurs identiques. Ces données sont prêtes pour une première comparaison de modèles ; la pertinence des pseudo-étiquettes et l’expressivité des caractéristiques constituent néanmoins des limites explicites de cette étude.

> **Portée des résultats :** les statistiques du dataset source ont été recalculées à partir du fichier `data.csv`. Les résultats relatifs à `zxcvbn`, aux 15 000 observations, aux caractéristiques et à la séparation sont ceux produits par les exécutions du notebook et communiqués pendant le projet. Les résultats numériques non communiqués n’ont pas été inventés.

## 1. Contexte et objectifs

L’application finale devra proposer une estimation du niveau de robustesse des mots de passe, accompagnée de recommandations, dans une architecture web sécurisée. La présente phase se concentre uniquement sur la **préparation des données nécessaires à l’apprentissage automatique** ; elle ne couvre ni l’authentification de l’application ni son déploiement.

Les objectifs opérationnels sont :

1. Comprendre la structure et la qualité du jeu de données fourni.
2. Décrire les distributions statistiques et les caractéristiques des mots de passe.
3. Examiner la validité méthodologique des classes initiales.
4. Constituer des pseudo-étiquettes de travail pour une expérimentation supervisée.
5. Extraire une représentation numérique explicable.
6. Répartir les observations en ensembles distincts pour l’entraînement, la validation et l’évaluation finale.

## 2. Données et environnement

### 2.1. Structure du dataset source

| Élément | Description |
|---|---|
| Fichier | `ai/data/raw/data.csv` |
| Observations | **669 879** |
| Colonne `password` | Chaîne représentant un mot de passe |
| Colonne `strength` | Classe initiale : `0` faible, `1` moyen, `2` fort |
| Origine indiquée | Dataset Kaggle utilisé pour le mini-projet ; référence exacte/URL à renseigner lors de la remise |

Le CSV contient des mots de passe incluant des virgules. La lecture a donc été adaptée en séparant chaque ligne sur **la dernière virgule**, qui délimite l’étiquette. Cette décision suppose que la dernière virgule sépare toujours le mot de passe de sa classe ; elle a été contrôlée sur les dimensions et les valeurs des étiquettes.

### 2.2. Outils et reproductibilité

Le travail a été réalisé dans `ai/notebooks/eda.ipynb`, avec les bibliothèques **Pandas**, **NumPy**, **Matplotlib**, **Seaborn**, **scikit-learn**, **zxcvbn** et **tqdm**. La logique d’extraction des caractéristiques est isolée dans `ai/src/features.py`. Les échantillonnages et recherches de séparation s’appuient sur des graines aléatoires explicites afin de faciliter la reproduction des résultats.

Les fichiers de données (`ai/data/`) restent locaux et exclus de Git. Les figures sont enregistrées sous `ai/reports/figures/`.

## 3. Qualité des données — étapes 1 et 2

Les vérifications ont été effectuées avant toute transformation des variables.

| Contrôle | Résultat |
|---|---:|
| Observations | **669 879** |
| Valeurs manquantes (`password` ou `strength`) | **0** |
| Mots de passe vides | **0** |
| Mots de passe composés uniquement d’espaces | **0** |
| Étiquettes hors des classes 0, 1 et 2 | **0** |
| Doublons de lignes | **0** |
| Mots de passe dupliqués | **0** |
| Mots de passe associés à plusieurs classes | **0** |
| Longueur inférieure à 4 caractères | **38** |
| Longueur supérieure à 64 caractères | **10** |
| Longueur supérieure à 72 caractères | **5** |

La longueur minimale relevée est **1 caractère**, la maximale **220 caractères**, la moyenne **10,01 caractères** et la médiane **9 caractères**.

**Interprétation.** Le jeu de données est cohérent sur les critères de structure analysés. Les longueurs extrêmes ne sont pas nécessairement des erreurs : elles peuvent correspondre à des cas pertinents pour un outil d’évaluation. L’absence d’anomalies de structure ne valide toutefois pas la qualité des classes de robustesse.

## 4. Analyse exploratoire — étape 3

### 4.1. Répartition des classes originales

| Classe | Effectif | Part du dataset |
|---|---:|---:|
| `0` — Faible | 89 702 | 13,39 % |
| `1` — Moyen | 496 801 | 74,16 % |
| `2` — Fort | 83 376 | 12,45 % |
| **Total** | **669 879** | **100 %** |

![Distribution des classes originales](figures/distribution_classes.png)

Le déséquilibre est marqué : la classe « moyen » représente près des trois quarts du dataset. Une métrique globale telle que l’accuracy pourrait masquer des performances insuffisantes sur les classes minoritaires. Le **F1-score macro** et la **matrice de confusion** seront donc particulièrement utiles lors de l’évaluation des modèles.

### 4.2. Longueur des mots de passe

| Classe initiale | Longueur minimale | Longueur maximale | Longueur moyenne |
|---|---:|---:|---:|
| Faible | 1 | 7 | 6,55 |
| Moyen | 8 | 13 | 9,62 |
| Fort | 14 | 220 | 16,04 |

![Distribution des longueurs par classe](figures/distribution_longueurs.png)

![Relation entre longueur et classe](figures/heatmap_longueur_robustesse.png)

La vérification sur **l’ensemble des 669 879 observations** a donné une correspondance de **100 %** avec la règle :

- `length <= 7` : classe `0` ;
- `8 <= length <= 13` : classe `1` ;
- `length >= 14` : classe `2`.

**Résultat critique.** Les étiquettes initiales sont une **fonction déterministe de la longueur**. Un modèle utilisant exclusivement cette variable reproduirait parfaitement les étiquettes historiques, sans démontrer une compréhension des motifs faciles à deviner ni de la résistance effective d’un mot de passe.

### 4.3. Composition des caractères

Le pourcentage des mots de passe contenant au moins un caractère d’une catégorie a été calculé pour chaque classe :

| Catégorie présente | Faible | Moyen | Fort |
|---|---:|---:|---:|
| Minuscules | 97,59 % | 97,95 % | 99,73 % |
| Majuscules | 1,88 % | 1,75 % | 92,09 % |
| Chiffres | 98,43 % | 99,22 % | 99,82 % |
| Caractères hors `[a-zA-Z0-9]` | 1,68 % | 1,21 % | 13,87 % |

![Catégories de caractères](figures/types_caracteres.png)

Les majuscules sont plus fréquentes dans la classe initiale « fort » ; les minuscules et chiffres sont très présents dans toutes les classes. **Cette corrélation ne prouve pas que ces éléments causent la robustesse**, puisque les étiquettes initiales dépendent uniquement de la longueur. Le comptage « caractères spéciaux » inclut également les espaces et les caractères non ASCII hors des plages indiquées.

## 5. Diagnostic des étiquettes — étape 4

Pour examiner les limites du classement initial, **450 mots de passe** ont été échantillonnés de manière équilibrée (**150 par classe originale**) puis évalués avec `zxcvbn`.

L’estimateur fournit un score de **0 à 4**. Pour correspondre au problème à trois classes, la transformation méthodologique suivante a été retenue :

| Score `zxcvbn` | Pseudo-classe retenue |
|---|---|
| 0 ou 1 | 0 — Faible |
| 2 | 1 — Moyen |
| 3 ou 4 | 2 — Fort |

Ce regroupement est un **choix de l’étude**, et non une équivalence universellement validée.

### 5.1. Matrice de comparaison (450 observations)

| Classe originale \ Classe `zxcvbn` | Faible | Moyen | Fort | Total |
|---|---:|---:|---:|---:|
| Faible | 85 | 65 | 0 | 150 |
| Moyen | 23 | 50 | 77 | 150 |
| Fort | 0 | 1 | 149 | 150 |
| **Total** | **108** | **116** | **226** | **450** |

![Comparaison des étiquettes sur 450 observations](figures/comparaison_etiquettes.png)

- **284/450** étiquettes concordent, soit **63,1 %** ;
- **166/450** étiquettes diffèrent, soit **36,9 %** ;
- dans la classe originale « moyen », **100/150** observations changent de catégorie ;
- dans la classe originale « fort », **149/150** conservent la catégorie « fort ».

La comparaison révèle une divergence substantielle des deux méthodes. **Elle ne désigne pas automatiquement `zxcvbn` comme vérité terrain** : celui-ci est également un estimateur, dépendant des motifs et dictionnaires qu’il reconnaît. De plus, l’échantillon de 450 observations est artificiellement équilibré ; son taux de désaccord ne peut pas être extrapolé directement à l’ensemble du dataset.

## 6. Construction des pseudo-étiquettes — étape 5

Pour poursuivre l’expérimentation, un échantillon **stratifié de 15 000 mots de passe** a été prélevé à partir du dataset original, en préservant approximativement les proportions initiales. Avant ce prélèvement, les **5 mots de passe de longueur supérieure à 72 caractères** ont été exclus du sous-ensemble éligible, conformément à la limite de l’implémentation `zxcvbn` utilisée. Le fichier original reste intact.

Pour chaque observation, les informations suivantes ont été conservées dans le fichier de travail local :

- `password` — mot de passe d’origine ;
- `strength` — classe initiale ;
- `score_zxcvbn` — score de 0 à 4 ;
- `strength_zxcvbn` — pseudo-classe regroupée de 0 à 2.

### 6.1. Distribution des nouvelles classes

| Pseudo-classe | Effectif sur 15 000 | Proportion |
|---|---:|---:|
| 0 — Faible | 2 818 | 18,79 % |
| 1 — Moyen | 4 278 | 28,52 % |
| 2 — Fort | 7 904 | 52,69 % |
| **Total** | **15 000** | **100 %** |

![Comparaison des distributions de classes](figures/comparaison_distribution_15k.png)

La nouvelle distribution diffère fortement de celle du dataset d’origine : la classe « fort » devient majoritaire. Cette modification traduit un **changement de définition opérationnelle des étiquettes**, et non une amélioration démontrée de la robustesse réelle des mots de passe.

> **Limite de traçabilité :** la matrice complète de comparaison originale/`zxcvbn` sur les 15 000 observations et son taux global de désaccord ont été calculés dans le notebook, mais leurs valeurs numériques n’ont pas été communiquées pour ce rapport. Ils devront être ajoutés s’ils sont retenus comme éléments de résultat. La figure compare les proportions de l’ensemble original complet à celles du sous-ensemble de 15 000 réétiqueté : ce ne sont pas deux répartitions calculées sur une population identique.

## 7. Extraction des caractéristiques — étape 6

La fonction `extract_features()` du module `ai/src/features.py` transforme chaque mot de passe en **neuf variables numériques** :

| Variable | Définition |
|---|---|
| `length` | Nombre total de caractères |
| `lowercase_count` | Nombre de lettres minuscules ASCII |
| `uppercase_count` | Nombre de lettres majuscules ASCII |
| `digit_count` | Nombre de chiffres ASCII |
| `special_count` | Nombre de caractères hors lettres et chiffres ASCII |
| `character_types` | Nombre des quatre catégories précédentes présentes |
| `unique_ratio` | Nombre de caractères distincts / longueur |
| `max_repetition` | Plus longue répétition consécutive d’un même caractère |
| `has_sequence` | Indicateur (0 ou 1) d’une suite alphabétique ou numérique ascendante/descendante de trois caractères |

Le dataset numérique `features_15000.csv` comporte **15 000 lignes et 10 colonnes** (neuf caractéristiques et `target`). Le mot de passe brut n’y figure pas. Les colonnes `score_zxcvbn`, `strength_zxcvbn` et `strength` ne sont **pas des variables explicatives** utilisées pour l’apprentissage : seule `target` sert de classe cible.

### 7.1. Statistiques descriptives

| Indicateur | Valeur sur les 15 000 observations |
|---|---:|
| Longueur moyenne | **9,99** |
| Longueur médiane | **9** |
| Longueur min. / max. | **2 / 68** |
| Minuscules, moyenne | **5,97** |
| Majuscules, moyenne | **0,80** |
| Chiffres, moyenne | **3,18** |
| Caractères spéciaux, moyenne | **0,05** |
| Types de caractères, moyenne | **2,13** |
| Ratio de caractères distincts, moyenne | **0,86** |
| Répétition maximale, moyenne | **1,34** |
| Fréquence de `has_sequence = 1` | **≈ 10 %** |

### 7.2. Moyennes des caractéristiques selon la pseudo-classe

| Variable | Faible (0) | Moyen (1) | Fort (2) |
|---|---:|---:|---:|
| `length` | 7,95 | 8,44 | 11,56 |
| `lowercase_count` | 5,04 | 5,21 | 6,71 |
| `uppercase_count` | 0,11 | 0,08 | 1,43 |
| `digit_count` | 2,77 | 3,13 | 3,36 |
| `special_count` | 0,03 | 0,02 | 0,07 |
| `character_types` | 2,00 | 2,00 | 2,25 |
| `unique_ratio` | 0,85 | 0,87 | 0,86 |
| `max_repetition` | 1,42 | 1,33 | 1,31 |
| `has_sequence` | 0,14 | 0,09 | 0,10 |

Les pseudo-mots de passe « forts » sont en moyenne plus longs et contiennent davantage de majuscules. En revanche, la diversité relative des caractères (`unique_ratio`) varie peu entre les classes. Ces observations décrivent des **associations** avec les pseudo-étiquettes, non des causalités de sécurité.

### 7.3. Limite de la représentation

Les analyses ont identifié **2 181 vecteurs de caractéristiques distincts**, dont **481** sont associés à plus d’une pseudo-classe. Autrement dit, des mots de passe différents peuvent présenter les neuf mêmes valeurs numériques tout en recevant des scores `zxcvbn` différents.

Cette ambiguïté montre que les neuf caractéristiques ne résument pas toute l’information considérée par `zxcvbn`, notamment des motifs contextuels ou de dictionnaire. Les **481 conflits** comptent des **vecteurs distincts** et ne doivent pas être interprétés comme 481 mots de passe erronés ni comme un taux d’erreur de classification.

## 8. Constitution des ensembles — étape 7

Les vecteurs identiques ayant parfois des classes différentes, une séparation simple ligne par ligne aurait exposé le modèle à des vecteurs répétés dans plusieurs ensembles. La méthode `GroupShuffleSplit` a donc été utilisée, en affectant les observations possédant un **même vecteur de caractéristiques** à un même groupe.

Deux découpages successifs (entraînement / temporaire, puis validation / test) ont été évalués sur **200 graines aléatoires reproductibles**. La répartition retenue minimise un critère combinant l’écart aux proportions visées (**70 % / 15 % / 15 %**) et l’écart aux proportions globales des trois classes. Les tailles obtenues peuvent différer légèrement de la cible, puisque les groupes ne sont pas nécessairement de taille égale.

### 8.1. Tailles obtenues

| Ensemble | Effectif | Proportion obtenue | Proportion visée |
|---|---:|---:|---:|
| Entraînement | **10 332** | **68,88 %** | 70 % |
| Validation | **2 433** | **16,22 %** | 15 % |
| Test | **2 235** | **14,90 %** | 15 % |
| **Total** | **15 000** | **100 %** | **100 %** |

### 8.2. Distribution des classes selon les ensembles

| Pseudo-classe | Ensemble complet | Entraînement | Validation | Test |
|---|---:|---:|---:|---:|
| Faible (0) | 18,79 % | 19,26 % | 16,97 % | 18,57 % |
| Moyen (1) | 28,52 % | 27,76 % | 31,81 % | 28,46 % |
| Fort (2) | 52,69 % | 52,98 % | 51,21 % | 52,98 % |

Les proportions restent globalement comparables, malgré un léger excès de classe « moyen » dans l’ensemble de validation. **Toutes les vérifications programmées ont réussi** : les 15 000 observations sont conservées, les trois classes apparaissent dans chaque ensemble et les identifiants de groupes ne se recoupent pas entre entraînement, validation et test.

Les données sont enregistrées dans `ai/data/processed/train.csv`, `validation.csv` et `test.csv`.

**Limite de la protection :** la séparation par vecteurs élimine le chevauchement **exact des neuf caractéristiques**, mais ne garantit pas l’absence de mots de passe voisins ou de motifs similaires entre ensembles. Le jeu de test doit rester réservé à **une évaluation finale**, après sélection du modèle sur la validation.

## 9. Discussion méthodologique

### 9.1. Qualité des étiquettes

La principale faiblesse du dataset initial n’était pas une erreur technique de format, mais une **définition trop pauvre de la robustesse**. Le recours à `zxcvbn` introduit une référence plus riche pour un exercice de classification supervisée, mais les nouvelles étiquettes demeurent des **pseudo-étiquettes**. Un bon score face à `zxcvbn` démontrera surtout la capacité d’un modèle à **reproduire cet estimateur**, pas nécessairement la résistance réelle aux attaques.

### 9.2. Couverture et biais

Le dataset initial présente un déséquilibre marqué et sa provenance précise, ses méthodes de constitution et son éventuel degré de représentativité des mots de passe réels doivent être documentés. Le sous-échantillon de 15 000 observations est relativement modeste par rapport aux 669 879 lignes disponibles. Le fait que la classe « fort » devienne majoritaire après pseudo-étiquetage devra être pris en compte dans les métriques d’évaluation.

### 9.3. Capacité descriptive des neuf caractéristiques

La longueur et les comptes de caractères sont simples à interpréter et peu coûteux à calculer. En revanche, ils ne capturent pas exhaustivement les séquences de clavier, les mots de dictionnaire, les variantes fréquentes et les connaissances spécifiques à un attaquant. Les 481 signatures contradictoires mettent en évidence cette limite. Une amélioration des caractéristiques pourra être envisagée **après établissement d’une performance de référence**.

### 9.4. Confidentialité et sécurité des données

Les fichiers contenant des mots de passe bruts restent en local (`ai/data/raw/` et `ai/data/processed/`) et sont exclus de Git. Les notebooks et rapports ne doivent pas afficher de mots de passe issus du dataset. Les sorties Jupyter doivent être revues avant publication. Les mots de passe saisis plus tard dans l’application à des fins d’évaluation **ne devront jamais être enregistrés**, conformément à l’exigence du projet ; les données de développement ne doivent pas être confondues avec des saisies utilisateur.

## 10. Conclusion et suite du travail

Les **sept premières étapes de la partie IA** ont permis de charger et contrôler un dataset de **669 879 observations**, d’en analyser les distributions, d’identifier la dépendance problématique des anciennes étiquettes à la longueur, puis de construire un échantillon de **15 000 mots de passe** doté de pseudo-étiquettes `zxcvbn`.

L’extraction de **neuf caractéristiques numériques** a produit un dataset cohérent sur le plan technique. Une séparation par groupes a ensuite fourni **10 332 observations d’entraînement, 2 433 de validation et 2 235 de test**, tout en évitant qu’un même vecteur apparaisse dans plusieurs ensembles.

**Le jeu de données est prêt pour une première expérimentation supervisée**, avec trois précautions essentielles :

1. considérer les classes `zxcvbn` comme des estimations, et non comme une vérité absolue ;
2. mesurer les performances par classe, notamment les mots de passe faibles classés à tort comme forts ;
3. distinguer la capacité à imiter `zxcvbn` de la fiabilité d’une évaluation indépendante de robustesse.

La **prochaine étape (étape 8)** consistera à établir une baseline fondée sur la longueur, entraîner **Logistic Regression**, **Decision Tree** et **Random Forest**, comparer les modèles sur la validation (accuracy, F1-score macro, précision/rappel par classe et matrice de confusion), puis évaluer une seule fois le modèle retenu sur le test. Des exemples synthétiques indépendants et une analyse des erreurs critiques devront compléter ces mesures.

## 11. Livrables et traçabilité

| Artefact | Localisation prévue | Rôle |
|---|---|---|
| Dataset original | `ai/data/raw/data.csv` | Source de l’analyse |
| Notebook d’analyse | `ai/notebooks/eda.ipynb` | Calculs, figures et vérifications |
| Extraction des caractéristiques | `ai/src/features.py` | Transformation d’un mot de passe en neuf variables |
| Dataset pseudo-étiqueté | `ai/data/processed/passwords_relabel_15000.csv` | Anciennes et nouvelles étiquettes |
| Dataset numérique | `ai/data/processed/features_15000.csv` | Caractéristiques + cible |
| Entraînement | `ai/data/processed/train.csv` | Ajustement des modèles |
| Validation | `ai/data/processed/validation.csv` | Comparaison et choix du modèle |
| Test | `ai/data/processed/test.csv` | Évaluation finale réservée |
| Figures | `ai/reports/figures/` | Visualisations des résultats |
| Rapport EDA | `ai/reports/rapport_eda.md` | Présente analyse |

**Note de provenance des figures :** les figures sur le dataset original sont recalculées à partir de `data.csv`. Les figures du diagnostic sur 450 observations et du réétiquetage à 15 000 observations sont reconstruites à partir des résultats numériques du notebook communiqués au cours du projet.

---

*Fin du rapport — Étapes 1 à 7. Mise à jour à prévoir après l’entraînement et l’évaluation finale, dans un rapport IA distinct.*
