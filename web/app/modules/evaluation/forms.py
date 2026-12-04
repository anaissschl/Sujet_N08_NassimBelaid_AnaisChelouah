from flask_wtf import FlaskForm
from wtforms import PasswordField, SubmitField
from wtforms.validators import InputRequired, Length


MAX_PASSWORD_LENGTH = 72


class PasswordEvaluationForm(FlaskForm):
    password = PasswordField(
        "Mot de passe à évaluer",
        validators=[
            InputRequired(message="Saisissez un mot de passe."),
            Length(max=MAX_PASSWORD_LENGTH, message="La limite est de %(max)d caractères."),
        ],
        render_kw={
            # HTML counts UTF-16 units and can block input before server validation.
            "maxlength": False,
            "aria-describedby": "password-help",
            "autocapitalize": "none",
            "spellcheck": "false",
        },
    )
    submit = SubmitField("Évaluer la robustesse")
