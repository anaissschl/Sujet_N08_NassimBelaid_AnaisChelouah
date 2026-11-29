
def max_repetition(password):
    """Calcule la plus longue répétition consécutive."""

    maximum = 1
    compteur = 1

    for i in range(1, len(password)):
        if password[i] == password[i - 1]:
            compteur += 1
            maximum = max(maximum, compteur)
        else:
            compteur = 1

    return maximum if password else 0


def has_sequence(password):
    """Détecte une séquence simple de 3 lettres ou chiffres."""

    password = password.lower()

    for i in range(len(password) - 2):
        segment = password[i:i + 3]

        lettres = all("a" <= c <= "z" for c in segment)
        chiffres = all("0" <= c <= "9" for c in segment)

        if lettres or chiffres:
            differences = [
                ord(segment[j + 1]) - ord(segment[j])
                for j in range(2)
            ]

            if differences in ([1, 1], [-1, -1]):
                return 1

    return 0


def extract_features(password):
    """Extrait les caractéristiques numériques d'un mot de passe."""

    longueur = len(password)

    minuscules = sum("a" <= c <= "z" for c in password)
    majuscules = sum("A" <= c <= "Z" for c in password)
    chiffres = sum("0" <= c <= "9" for c in password)
    speciaux = longueur - minuscules - majuscules - chiffres

    types_caracteres = sum(
        count > 0
        for count in [minuscules, majuscules, chiffres, speciaux]
    )

    return {
        "length": longueur,
        "lowercase_count": minuscules,
        "uppercase_count": majuscules,
        "digit_count": chiffres,
        "special_count": speciaux,
        "character_types": types_caracteres,
        "unique_ratio": len(set(password)) / longueur if longueur else 0,
        "max_repetition": max_repetition(password),
        "has_sequence": has_sequence(password)
    }
