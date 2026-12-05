"""Contrat partagé de la sortie IA vers le web (aucune inférence)."""
from types import MappingProxyType

CLASS_TO_STRENGTH = MappingProxyType({0: "weak", 1: "medium", 2: "strong"})
APPROVED_RECOMMENDATIONS = frozenset({
    "Privilégiez un mot de passe plus long.",
    "Évitez les répétitions de caractères.",
    "Évitez les séquences prévisibles.",
    "Variez les caractères sans utiliser de motifs prévisibles.",
    "Utilisez un mot de passe unique pour chaque compte.",
})


def recommendations_are_approved(strength: str, recommendations: object) -> bool:
    """Autorise uniquement les messages statiques issus du pipeline original."""
    return (
        type(strength) is str
        and strength in CLASS_TO_STRENGTH.values()
        and isinstance(recommendations, list)
        and all(type(item) is str and item in APPROVED_RECOMMENDATIONS
                for item in recommendations)
    )
