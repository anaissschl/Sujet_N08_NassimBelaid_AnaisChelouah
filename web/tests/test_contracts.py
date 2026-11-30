def test_anonymous_client(client):
    
    response = client.get("/__test__/identity")

    assert response.status_code == 200

    assert response.json == {
        "authenticated": False,
        "role": None
    }


def test_authenticated_user(user_client):

    response = user_client.get("/__test__/identity")

    assert response.status_code == 200

    assert response.json == {
        "authenticated": True,
        "role": "USER"
    }


def test_authenticated_admin(admin_client):

    response = admin_client.get("/__test__/identity")

    assert response.status_code == 200

    assert response.json == {
        "authenticated": True,
        "role": "ADMIN"
    }


def test_disabled_user(app, make_user):

    user = make_user("disabled_user", active=False)

    client = app.test_client(user=user)

    response = client.get("/__test__/identity")

    assert response.json == {
        "authenticated": False,
        "role": None
    }