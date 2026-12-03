from flask_wtf import FlaskForm

from wtforms import (
    StringField,
    PasswordField,
    SubmitField,
)

from wtforms.validators import (
    DataRequired,
    Length,
    Email,
    EqualTo,
    Regexp,
)


def normalize_identifier(value):
    return value.strip().lower() if value else value


class RegistrationForm(FlaskForm):

    username = StringField(
        "Nom d'utilisateur",
        filters=[normalize_identifier],
        validators=[
            DataRequired(
                message="Le nom d'utilisateur est obligatoire."
            ),
            Length(
                min=3,
                max=80,
                message="Utilisez entre 3 et 80 caractères."
            ),
            Regexp(
                r"^[a-z0-9_.-]+\Z",
                message="Le nom d'utilisateur contient des caractères interdits."
            ),
        ],
    )

    email = StringField(
        "Adresse email",
        filters=[normalize_identifier],
        validators=[
            DataRequired(
                message="L'adresse email est obligatoire."
            ),
            Length(
                max=255,
                message="L'adresse email est trop longue."
            ),
            Email(
                message="Veuillez saisir une adresse email valide.",
                check_deliverability=False
            ),
        ],
    )

    password = PasswordField(
        "Mot de passe",
        validators=[
            DataRequired(
                message="Le mot de passe est obligatoire."
            ),
            Length(
                min=12,
                max=128,
                message="Utilisez entre 12 et 128 caractères."
            ),
        ],
    )

    confirm_password = PasswordField(
        "Confirmer le mot de passe",
        validators=[
            DataRequired(
                message="Veuillez confirmer votre mot de passe."
            ),
            EqualTo(
                "password",
                message="Les mots de passe ne correspondent pas."
            ),
        ],
    )

    submit = SubmitField("Créer mon compte")


class LoginForm(FlaskForm):
    email = StringField(
        "Adresse email",
        filters=[normalize_identifier],
        validators=[DataRequired(message="Adresse email obligatoire."),
                    Length(max=255, message="Adresse email trop longue."),
                    Email(message="Adresse email invalide.", check_deliverability=False)],
    )
    password = PasswordField(
        "Mot de passe",
        validators=[DataRequired(message="Mot de passe obligatoire."),
                    Length(max=128, message="Mot de passe trop long.")],
    )
    submit = SubmitField("Se connecter")
