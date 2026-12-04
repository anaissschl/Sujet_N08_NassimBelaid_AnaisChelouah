from html.parser import HTMLParser
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from flask import session, url_for
from flask_wtf.csrf import validate_csrf
from jinja2 import ChoiceLoader, DictLoader

from app.extensions import db
from app.models import Role, User
from app.modules.admin import services
from app.security import permissions


class PageNavigation(HTMLParser):
    def __init__(self, response):
        super().__init__()
        self.html = response.get_data(as_text=True)
        self.links = []
        self.resources = []
        self.nav_forms = []
        self.nav_csrf = []
        self.current_form = None
        self.in_navigation = False
        self.feed(self.html)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "nav" and "app-navbar" in attrs.get("class", "").split():
            self.in_navigation = True
        if tag == "a" and self.in_navigation:
            self.links.append(attrs)
        if tag == "form" and self.in_navigation:
            self.current_form = attrs
            self.nav_forms.append(attrs)
        if tag == "input" and self.in_navigation and attrs.get("name") == "csrf_token":
            self.nav_csrf.append((self.current_form, attrs))
        if tag == "script" or (tag == "link" and attrs.get("rel") == "stylesheet"):
            self.resources.append(attrs.get("src") if tag == "script" else attrs.get("href"))

    def handle_endtag(self, tag):
        if tag == "form":
            self.current_form = None
        if tag == "nav":
            self.in_navigation = False

    def protected_links(self, app):
        with app.test_request_context():
            urls = {url_for("evaluation.index"), url_for("admin.index")}
        return [(attrs["href"], attrs.get("aria-current")) for attrs in self.links if attrs.get("href") in urls]


@pytest.mark.parametrize("fixture_name, expected", [
    ("client", []),
    ("user_client", [("/evaluation/", None)]),
    ("admin_client", [("/evaluation/", None), ("/admin/", None)]),
])
def test_home_links_follow_role_without_duplicates(app, request, fixture_name, expected):
    response = request.getfixturevalue(fixture_name).get("/")
    assert response.status_code == 200
    page = PageNavigation(response)
    assert page.protected_links(app) == expected
    for path in ("/evaluation/", "/admin/"):
        assert page.html.count(f'href="{path}"') == sum(link == path for link, _ in expected)


@pytest.mark.parametrize("fixture_name, markers", [
    ("client", {"pending_user_id": 1, "pending_auth_at": 1_700_000_000}),
    ("admin_client", {"pending_user_id": 1}),
    ("admin_client", {"pending_auth_at": 1_700_000_000}),
    ("admin_client", {"pending_user_id": 1, "pending_auth_at": 1_700_000_000}),
])
def test_partial_mfa_hides_links_and_denies_direct_access(app, request, fixture_name, markers):
    client = request.getfixturevalue(fixture_name)
    with client.session_transaction() as state:
        state.update(markers)

    home = client.get("/")
    assert home.status_code == 200
    assert PageNavigation(home).protected_links(app) == []
    for path in ("/evaluation/", "/admin/"):
        response = client.get(path)
        expected = 401 if fixture_name == "client" else 302
        assert response.status_code == expected
        if expected == 302:
            assert response.headers["Location"] == "/auth/login"
        assert PageNavigation(response).protected_links(app) == []


@pytest.mark.parametrize("role", [Role.USER, Role.ADMIN])
def test_disabled_account_hides_links_and_denies_direct_access(app, make_user, role):
    account = make_user("disabled_account", role=role, active=False)
    client = app.test_client(user=account)

    home = client.get("/")
    assert home.status_code == 200
    assert PageNavigation(home).protected_links(app) == []
    for path in ("/evaluation/", "/admin/"):
        denied = client.get(path)
        assert denied.status_code == 302
        assert denied.headers["Location"] == "/auth/login"


def test_unknown_role_hides_links_and_is_forbidden(app, client, monkeypatch):
    identity = SimpleNamespace(is_authenticated=True, is_active=True, role="UNKNOWN", is_admin=True)
    monkeypatch.setattr(permissions, "current_user", identity)

    home = client.get("/")
    assert home.status_code == 200
    assert PageNavigation(home).protected_links(app) == []
    for path in ("/evaluation/", "/admin/"):
        assert client.get(path).status_code == 403


def test_links_are_removed_after_deactivation(app, admin_client, admin):
    assert len(PageNavigation(admin_client.get("/")).protected_links(app)) == 2
    with app.app_context():
        db.session.get(User, admin.id).is_active = False
        db.session.commit()

    assert PageNavigation(admin_client.get("/")).protected_links(app) == []
    denied = admin_client.get("/admin/")
    assert denied.status_code == 302
    assert denied.headers["Location"] == "/auth/login"


@pytest.mark.parametrize("path, expected", [
    ("/evaluation/", [("/evaluation/", "page"), ("/admin/", None)]),
    ("/admin/", [("/evaluation/", None), ("/admin/", "page")]),
    ("/admin/?q=nom&status=active&page=2", [("/evaluation/", None), ("/admin/", "page")]),
    ("/page-absente", [("/evaluation/", None), ("/admin/", None)]),
])
def test_current_page_and_error_navigation(app, admin_client, path, expected):
    response = admin_client.get(path)
    assert response.status_code == (404 if path == "/page-absente" else 200)
    assert PageNavigation(response).protected_links(app) == expected


def test_status_confirmation_marks_administration_section(app, admin_client, user, monkeypatch):
    def unexpected_revocation(user_id):
        pytest.fail("The confirmation page must not revoke a session.")

    monkeypatch.setattr(services, "_load_session_revoker", lambda: unexpected_revocation)
    response = admin_client.get(f"/admin/users/{user.id}/status/confirm?is_active=0")

    assert response.status_code == 200
    assert PageNavigation(response).protected_links(app) == [
        ("/evaluation/", None), ("/admin/", "location")
    ]


def test_direct_access_remains_protected(app, client, user_client):
    for path in ("/evaluation/", "/admin/"):
        response = client.get(path)
        assert response.status_code == 302
        assert response.headers["Location"] == "/auth/login"
        assert PageNavigation(response).protected_links(app) == []

    evaluation = user_client.get("/evaluation/")
    assert evaluation.status_code == 200
    assert PageNavigation(evaluation).protected_links(app) == [("/evaluation/", "page")]

    forbidden = user_client.get("/admin/")
    assert forbidden.status_code == 403
    assert PageNavigation(forbidden).protected_links(app) == [("/evaluation/", None)]


def test_base_keeps_both_navigation_components(app, admin_client, monkeypatch):
    auth_fragment = DictLoader({"components/nav_auth.html": "<span>Fragment auth de test</span>"})
    monkeypatch.setattr(app.jinja_env, "loader", ChoiceLoader([auth_fragment, app.jinja_env.loader]))

    response = admin_client.get("/")
    assert response.status_code == 200
    assert b"Fragment auth de test" in response.data
    assert len(PageNavigation(response).protected_links(app)) == 2


def test_navigation_uses_local_resources_and_keeps_security_headers(app, admin_client, admin):
    response = admin_client.get("/", base_url="https://localhost")
    assert response.status_code == 200
    page = PageNavigation(response)
    assert page.protected_links(app) == [("/evaluation/", None), ("/admin/", None)]
    assert page.resources
    for resource in page.resources:
        assert resource and resource.startswith("/static/")
        assert not urlsplit(resource).netloc

    navbar = page.html.split('<nav class="container app-navbar"', 1)[1].split("</nav>", 1)[0]
    assert admin.password_hash not in navbar and admin.mfa_secret_encrypted not in navbar
    assert all(name not in navbar for name in (
        "pending_user_id", "pending_auth_at", "pending_session_token", "auth_session_token", "_user_id",
        "password_hash", "mfa_secret_encrypted", "mfa_last_used_step", "token_hash",
    ))
    # The sole permitted CSRF field belongs to the real POST logout form.
    assert len(page.nav_forms) == len(page.nav_csrf) == 1
    form, field = page.nav_csrf[0]
    assert form is page.nav_forms[0]
    assert form.get("method", "").lower() == "post" and form.get("action") == "/auth/logout"
    assert field.get("type") == "hidden" and field.get("value")
    assert navbar.count("csrf_token") == 1
    with admin_client.session_transaction() as state:
        seed = state["csrf_token"]
        assert state["auth_session_token"] not in navbar
        assert seed not in navbar
    with app.test_request_context():
        session["csrf_token"] = seed
        validate_csrf(field["value"])
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
    assert response.headers["Strict-Transport-Security"] == "max-age=31536000"
    policy = response.headers["Content-Security-Policy"]
    assert "'unsafe-inline'" not in policy
    assert all(directive in policy for directive in ("script-src 'self'", "style-src 'self'", "form-action 'self'"))
