"""Provisionnement administratif explicite depuis un terminal autorisé."""
import warnings
from getpass import GetPassWarning

import click
from argon2.exceptions import HashingError
from flask.cli import with_appcontext

from .services import (
    provision_admin,
    RegistrationValidationError,
    RegistrationConflict,
    RegistrationPersistenceError,
)


@click.command("create-admin")
@with_appcontext
def create_admin():
    """Créer un nouveau compte ADMIN ; le MFA reste obligatoire à la connexion."""
    username = click.prompt("Nom d'utilisateur", type=str)
    email = click.prompt("Adresse email", type=str)
    # Refuser le mode de secours de getpass qui pourrait afficher la saisie.
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = click.prompt("Mot de passe (12 à 128 caractères)", hide_input=True, type=str)
            confirmation = click.prompt("Confirmer le mot de passe", hide_input=True, type=str)
    except GetPassWarning:
        raise click.ClickException("Utilisez un terminal interactif permettant une saisie masquée.") from None
    if password != confirmation:
        raise click.ClickException("Les mots de passe ne correspondent pas.")
    try:
        provision_admin(username, email, password)
    except RegistrationValidationError as exc:
        # Messages fixes du service ; aucune valeur soumise.
        raise click.ClickException(str(exc)) from None
    except RegistrationConflict:
        raise click.ClickException("Identifiants déjà utilisés. Aucun compte existant n'a été modifié.") from None
    except (RegistrationPersistenceError, HashingError):
        raise click.ClickException("Impossible de créer le compte. Vérifiez la base initialisée et les droits locaux.") from None
    finally:
        del password, confirmation
    click.echo("Compte ADMIN créé. Configurez le MFA lors de sa première connexion.")
