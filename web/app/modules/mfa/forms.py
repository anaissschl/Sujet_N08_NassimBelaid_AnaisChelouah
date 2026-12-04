from flask_wtf import FlaskForm
from wtforms import PasswordField, SubmitField
from wtforms.validators import InputRequired, Regexp


class SetupForm(FlaskForm):
    submit = SubmitField("Générer mon QR code")

class ActivationForm(FlaskForm):
    code = PasswordField(
        "Code à six chiffres",
        validators=[
            InputRequired(message="Saisissez le code de votre application."),
            Regexp(r"[0-9]{6}\Z", message="Le code doit contenir exactement six chiffres."),
        ],
        render_kw={"inputmode": "numeric", "maxlength": "6", "pattern": "[0-9]{6}"},
    )
    submit = SubmitField("Activer le MFA")


class VerificationForm(ActivationForm):
    submit = SubmitField("Vérifier le code")
