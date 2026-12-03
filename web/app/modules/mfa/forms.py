from flask_wtf import FlaskForm
from wtforms import SubmitField


class SetupForm(FlaskForm):
    submit = SubmitField("Générer mon QR code")