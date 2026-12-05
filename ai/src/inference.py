import numpy as np
import pandas as pd

if __package__:
    from .features import extract_features
else:
    from features import extract_features

CLASSES = {
    0: "Faible",
    1: "Moyen",
    2: "Fort"
}


def predire_avec_seuil(probabilites, classes, seuil_fort=0.50):
    """Applique un seuil minimum à la prédiction Fort."""

    classes = np.asarray(classes)
    predictions = classes[
        np.argmax(probabilites, axis=1)
    ].copy()

    indice_fort = np.where(classes == 2)[0][0]

    masque = (
        (predictions == 2)
        & (probabilites[:, indice_fort] < seuil_fort)
    )

    autres = np.where(classes != 2)[0]

    indices_alternatifs = autres[
        np.argmax(probabilites[:, autres], axis=1)
    ]

    predictions[masque] = classes[
        indices_alternatifs[masque]
    ]

    return predictions


def predire_prudemment(modele, X, seuil=0.50):
    """Prédiction IA avec contrôle des motifs prévisibles."""

    probabilites = modele.predict_proba(X)

    predictions = predire_avec_seuil(
        probabilites,
        modele.classes_,
        seuil
    )

    risque_eleve = (
        (X["max_repetition"] >= 4)
        | (
            (X["unique_ratio"] <= 0.40)
            & (X["length"] >= 8)
        )
        | (
            (X["has_sequence"] == 1)
            & (X["digit_count"] >= 4)
            & (X["character_types"] <= 2)
        )
    ).to_numpy()

    risque_modere = (
        (X["has_sequence"] == 1)
        & (X["digit_count"] >= 4)
    ).to_numpy()

    predictions[
        (predictions == 2) & risque_eleve
    ] = 0

    predictions[
        (predictions == 2) & risque_modere
    ] = 1

    return predictions


def evaluer_mot_de_passe(
    password,
    modele,
    colonnes,
    seuil=0.50,
    avec_controle=True
):
    """Évalue un mot de passe sans l'enregistrer."""

    if not isinstance(password, str) or not password:
        raise ValueError("Mot de passe non valide.")

    # Périmètre couvert par les données de réétiquetage
    if len(password) > 72:
        raise ValueError(
            "Longueur supérieure au périmètre évalué."
        )

    caracteristiques = extract_features(password)

    X = pd.DataFrame(
        [caracteristiques],
        columns=colonnes
    )

    if avec_controle:
        prediction = predire_prudemment(
            modele, X, seuil
        )
    else:
        prediction = predire_avec_seuil(
            modele.predict_proba(X),
            modele.classes_,
            seuil
        )

    classe = int(prediction[0])

    recommandations = []

    if caracteristiques["length"] < 12:
        recommandations.append(
            "Privilégiez un mot de passe plus long."
        )

    if caracteristiques["max_repetition"] >= 3:
        recommandations.append(
            "Évitez les répétitions de caractères."
        )

    if caracteristiques["has_sequence"]:
        recommandations.append(
            "Évitez les séquences prévisibles."
        )

    if caracteristiques["character_types"] <= 2:
        recommandations.append(
            "Variez les caractères sans utiliser "
            "de motifs prévisibles."
        )

    if not recommandations:
        recommandations.append(
            "Utilisez un mot de passe unique "
            "pour chaque compte."
        )

    return {
        "classe": classe,
        "niveau": CLASSES[classe],
        "recommandations": recommandations
    }
