from flask_wtf import FlaskForm
from wtforms import HiddenField
from wtforms.validators import ValidationError


def valid_status_values(values):
    return values in (["0"], ["1"])


class AccountStatusForm(FlaskForm):
    is_active = HiddenField()

    def validate_is_active(self, field):
        if not valid_status_values(field.raw_data):
            raise ValidationError("Le statut doit être indiqué une seule fois, avec la valeur 0 ou 1.")
