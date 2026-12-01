import pytest

from app.modules.auth.forms import RegistrationForm


def valid_data():
    return {
        "username": "test_user",
        "email": "test@example.com",
        "password": "SyntheticTestPassword123!",
        "confirm_password": "SyntheticTestPassword123!",
    }


def test_valid_registration_form(app):

    data = valid_data()
    data["username"] = " Test_User "
    data["email"] = " TEST@EXAMPLE.COM "

    with app.test_request_context(
        method="POST",
        data=data
    ):
        form = RegistrationForm(meta={"csrf": False})

        assert form.validate()
        assert form.username.data == "test_user"
        assert form.email.data == "test@example.com"


@pytest.mark.parametrize(
    "field,value",
    [
        ("username", ""),
        ("username", "ab"),
        ("username", "a" * 81),
        ("username", "invalid username"),
        ("email", ""),
        ("email", "invalid-email"),
        ("password", ""),
        ("password", "a" * 11),
        ("password", "a" * 129),
        ("confirm_password", "DifferentPassword123!"),
        ("confirm_password", ""),
    ],
)
def test_invalid_registration_form(app, field, value):

    data = valid_data()
    data[field] = value

    with app.test_request_context(
        method="POST",
        data=data
    ):
        form = RegistrationForm(meta={"csrf": False})

        assert not form.validate()
        assert field in form.errors


def test_password_is_not_normalized(app):

    password = " SyntheticPassword123! "

    data = valid_data()
    data["password"] = password
    data["confirm_password"] = password

    with app.test_request_context(
        method="POST",
        data=data
    ):
        form = RegistrationForm(meta={"csrf": False})

        assert form.validate()
        assert form.password.data == password


def test_registration_form_has_no_role_field(app):

    data = valid_data()
    data["role"] = "ADMIN"

    with app.test_request_context(
        method="POST",
        data=data
    ):
        form = RegistrationForm(meta={"csrf": False})

        assert form.validate()
        assert not hasattr(form, "role")
