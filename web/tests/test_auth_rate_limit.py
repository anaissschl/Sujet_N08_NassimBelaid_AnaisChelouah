import re

from app.models import User


REGISTER_URL = "/auth/register"

TEST_PASSWORD = "SyntheticTestPassword123!"


def registration_data(client, ip="127.0.0.1"):

    response = client.get(
        REGISTER_URL,
        environ_overrides={"REMOTE_ADDR": ip},
    )

    assert response.status_code == 200

    match = re.search(
        r'name="csrf_token"[^>]*value="([^"]+)"',
        response.get_data(as_text=True),
    )

    assert match is not None

    return {
        "username": "rate_test",
        "email": "rate_test@example.com",
        "password": TEST_PASSWORD,
        "confirm_password": TEST_PASSWORD,
        "csrf_token": match.group(1),
    }


def test_get_requests_do_not_consume_limit(client):

    # Les consultations GET restent autorisées.
    for _ in range(10):

        response = client.get(REGISTER_URL)

        assert response.status_code == 200

    data = registration_data(client)

    response = client.post(
        REGISTER_URL,
        data=data,
    )

    assert response.status_code == 303


def test_invalid_submissions_consume_limit(app, client):

    data = registration_data(client)

    invalid_data = {
        **data,
        "confirm_password": "DifferentPassword123!",
    }

    for _ in range(5):

        response = client.post(
            REGISTER_URL,
            data=invalid_data,
        )

        assert response.status_code == 400

    # Même une inscription valide est ensuite bloquée.
    response = client.post(
        REGISTER_URL,
        data=data,
    )

    assert response.status_code == 429

    with app.app_context():

        assert User.query.count() == 0


def test_rate_limit_shared_between_clients(app, client):

    data = registration_data(client)

    invalid_data = {
        **data,
        "confirm_password": "DifferentPassword123!",
    }

    for _ in range(5):

        response = client.post(
            REGISTER_URL,
            data=invalid_data,
        )

        assert response.status_code == 400

    # Nouveau navigateur, mais même adresse IP.
    other_client = app.test_client()

    response = other_client.post(
        REGISTER_URL,
        data=registration_data(other_client),
    )

    assert response.status_code == 429


def test_rate_limit_isolated_by_ip(client):

    first_ip = "192.0.2.10"
    second_ip = "192.0.2.20"

    data = registration_data(client, first_ip)

    invalid_data = {
        **data,
        "confirm_password": "DifferentPassword123!",
    }

    for _ in range(5):

        response = client.post(
            REGISTER_URL,
            data=invalid_data,
            environ_overrides={"REMOTE_ADDR": first_ip},
        )

        assert response.status_code == 400

    blocked_response = client.post(
        REGISTER_URL,
        data=data,
        environ_overrides={"REMOTE_ADDR": first_ip},
    )

    assert blocked_response.status_code == 429

    allowed_response = client.post(
        REGISTER_URL,
        data=registration_data(client, second_ip),
        environ_overrides={"REMOTE_ADDR": second_ip},
    )

    assert allowed_response.status_code == 303


def test_rate_limit_error_response(client):

    data = registration_data(client)

    data["confirm_password"] = "DifferentPassword123!"

    for _ in range(5):

        response = client.post(
            REGISTER_URL,
            data=data,
        )

        assert response.status_code == 400

    response = client.post(
        REGISTER_URL,
        data=data,
    )

    html = response.get_data(as_text=True)

    assert response.status_code == 429
    assert "Trop de tentatives" in html

    assert "Retry-After" in response.headers
    assert response.headers["X-RateLimit-Limit"] == "5"

    assert TEST_PASSWORD not in html
    assert "DifferentPassword123!" not in html


def test_forwarded_header_does_not_bypass_limit(client):

    data = registration_data(client)

    data["confirm_password"] = "DifferentPassword123!"

    for _ in range(5):

        response = client.post(
            REGISTER_URL,
            data=data,
        )

        assert response.status_code == 400

    response = client.post(
        REGISTER_URL,
        data=data,
        headers={
            "X-Forwarded-For": "192.0.2.100",
        },
    )

    assert response.status_code == 429
