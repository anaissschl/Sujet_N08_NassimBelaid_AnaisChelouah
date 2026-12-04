from datetime import datetime
from html.parser import HTMLParser
from re import findall
from urllib.parse import parse_qs, urlsplit

import pytest
from flask import session, url_for
from flask_wtf.csrf import generate_csrf
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import Role, User
from app.modules.admin import routes


ADMIN_URL = "/admin/"


@pytest.fixture
def forbid_listing(monkeypatch):
    def unexpected_call(**criteria):
        pytest.fail("Listing must not run for a rejected request.")

    monkeypatch.setattr(routes, "list_user_accounts", unexpected_call)


def assert_admin_page_denied(response, status):
    assert response.status_code == status
    if status == 302:
        assert response.headers["Location"] == "/auth/login"
    assert b'id="admin-title"' not in response.data
    assert b"Gestion des comptes" not in response.data
    assert response.headers["Cache-Control"] == "no-store"


def test_active_admin_can_open_the_page(admin_client):
    response = admin_client.get(ADMIN_URL)

    assert response.status_code == 200
    assert b'<h1 id="admin-title">Administration</h1>' in response.data


@pytest.mark.parametrize("client_fixture, status", [("client", 302), ("user_client", 403)])
def test_admin_page_requires_an_administrator(request, client_fixture, status, forbid_listing):
    client = request.getfixturevalue(client_fixture)

    assert_admin_page_denied(client.get(ADMIN_URL), status)


def test_pending_mfa_blocks_an_admin_session(admin_client, admin, forbid_listing):
    with admin_client.session_transaction() as state:
        state["pending_user_id"] = admin.id
        state["pending_auth_at"] = 1_700_000_000

    assert_admin_page_denied(admin_client.get(ADMIN_URL), 302)


def test_disabled_admin_cannot_open_the_page(app, make_user, forbid_listing):
    disabled = make_user("disabled_admin", role=Role.ADMIN, active=False)
    client = app.test_client(user=disabled)

    assert_admin_page_denied(client.get(ADMIN_URL), 302)


def test_admin_disabled_during_session_is_denied_on_next_request(app, admin_client, admin):
    assert admin_client.get(ADMIN_URL).status_code == 200
    with app.app_context():
        account = db.session.get(User, admin.id)
        account.is_active = False
        db.session.commit()

    assert_admin_page_denied(admin_client.get(ADMIN_URL), 302)


def test_admin_registers_separate_read_and_write_routes(app, admin_client):
    with app.test_request_context():
        assert url_for("admin.index") == ADMIN_URL
        csrf_token = generate_csrf()
        csrf_seed = session["csrf_token"]

    admin_rules = [rule for rule in app.url_map.iter_rules() if rule.rule.startswith(ADMIN_URL)]
    assert {rule.endpoint: (rule.rule, rule.methods) for rule in admin_rules} == {
        "admin.index": (ADMIN_URL, {"GET", "HEAD", "OPTIONS"}),
        "admin.confirm_status": (ADMIN_URL + "users/<int:user_id>/status/confirm", {"GET", "HEAD", "OPTIONS"}),
        "admin.set_active": (ADMIN_URL + "users/<int:user_id>/status", {"POST", "OPTIONS"}),
    }

    with admin_client.session_transaction() as state:
        state["csrf_token"] = csrf_seed

    response = admin_client.post(ADMIN_URL, data={"csrf_token": csrf_token})
    assert response.status_code == 405
    assert "POST" not in response.headers["Allow"]
    assert b'id="admin-title"' not in response.data


def test_admin_get_selects_only_public_listing_fields(app, admin_client, admin, user):
    with app.app_context():
        engine = db.engine

    queries = []

    def capture_sql(connection, cursor, statement, parameters, context, executemany):
        queries.append((" ".join(statement.split()), parameters))

    event.listen(engine, "before_cursor_execute", capture_sql)
    try:
        response = admin_client.get(ADMIN_URL)
    finally:
        event.remove(engine, "before_cursor_execute", capture_sql)

    assert response.status_code == 200
    # Two authentication reads (server session + identity), then the
    # two listing reads (global counts + public account projection).
    assert len(queries) == 4
    assert all(statement.startswith("SELECT ") for statement, _ in queries)
    session_queries = [(sql, params) for sql, params in queries if "FROM auth_sessions " in sql]
    identity_queries = [(sql, params) for sql, params in queries
                        if "FROM users WHERE users.id = ?" in sql]
    listing_queries = [(sql, params) for sql, params in queries
                       if "FROM users " in sql and "users.role = ?" in sql]
    assert len(session_queries) == len(identity_queries) == 1
    assert len(listing_queries) == 2
    statement, parameters = session_queries[0]
    assert "JOIN users" in statement and "auth_sessions.token_hash = ?" in statement
    assert "auth_sessions.user_id = ?" in statement and admin.id in parameters
    assert "auth_sessions.revoked_at IS NULL" in statement
    assert "users.is_active IS 1" in statement and "users.mfa_enabled IS 1" in statement
    assert identity_queries[0][1] == (admin.id,)
    for statement, parameters in listing_queries:
        assert Role.USER.value in parameters
        assert all(field not in statement for field in ("password_hash", "mfa_secret_encrypted", "mfa_last_used_step", "token_hash"))

    html = response.get_data(as_text=True)
    assert admin.username not in html and admin.email not in html
    assert user.username in html and user.email in html
    assert user.created_at.strftime("%d/%m/%Y") in html
    for account in (admin, user):
        assert account.password_hash not in html
        assert account.mfa_secret_encrypted not in html
    assert all(field not in html for field in ("password_hash", "mfa_secret_encrypted", "mfa_last_used_step"))


class PageTags(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def test_admin_interface_displays_zero_counts_and_accessible_empty_table(admin_client):
    html = admin_client.get(ADMIN_URL).get_data(as_text=True)
    content = html.split('<section class="admin-container"', 1)[1].split("</main>", 1)[0]
    tags = PageTags(content).tags

    assert all(label in content for label in ("Comptes utilisateurs", "Comptes actifs", "Comptes désactivés"))
    assert findall(r"<dd>(\d+)</dd>", content) == ["0", "0", "0"]
    assert "Aucun compte utilisateur enregistré." in content
    assert "La gestion concerne les comptes utilisateurs (rôle USER)." in content
    assert ("caption", {"class": "visually-hidden"}) in tags
    assert sum(tag == "th" and attrs.get("scope") == "col" for tag, attrs in tags) == 6
    assert sum(tag == "tr" for tag, _ in tags) == 2
    assert ("td", {"colspan": "6", "class": "admin-table-pending"}) in tags
    assert ("div", {
        "class": "admin-table-scroll", "role": "region", "aria-labelledby": "admin-accounts-title", "tabindex": "0", "aria-describedby": "admin-table-help",
    }) in tags
    assert ("form", {"class": "admin-filters", "method": "get", "action": ADMIN_URL}) in tags
    assert {attrs.get("for") for tag, attrs in tags if tag == "label"} == {"admin-query", "admin-status"}
    assert [(tag, attrs.get("type")) for tag, attrs in tags if tag == "button"] == [("button", "submit")]
    icons = [attrs for tag, attrs in tags if tag == "svg"]
    assert icons and all(attrs.get("aria-hidden") == "true" and attrs.get("focusable") == "false" for attrs in icons)


def test_admin_page_keeps_security_headers_and_uses_local_assets(admin_client):
    response = admin_client.get(ADMIN_URL, base_url="https://localhost")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Referrer-Policy"] == "same-origin"
    assert response.headers["Strict-Transport-Security"] == "max-age=31536000"
    assert response.headers["X-Frame-Options"] == "DENY"
    policy = response.headers["Content-Security-Policy"]
    assert "script-src 'self'" in policy and "style-src 'self'" in policy
    assert "'unsafe-inline'" not in policy

    tags = PageTags(response.get_data(as_text=True)).tags
    styles = [attrs["href"] for tag, attrs in tags if tag == "link" and attrs.get("rel") == "stylesheet"]
    assert "/static/css/admin.css" in styles
    assert all(path.startswith("/static/") for path in styles)
    assert [attrs.get("src") for tag, attrs in tags if tag == "script"] == [
        "/static/js/main.js", "/static/js/admin.js",
    ]
    assert not any(tag == "style" or "style" in attrs or any(name.startswith("on") for name in attrs)
                   for tag, attrs in tags)
    icons = [attrs["href"] for tag, attrs in tags if tag == "use"]
    assert icons and all(path.startswith("/static/images/admin-icons.svg#") for path in icons)
    assert admin_client.get("/static/js/admin.js").status_code == 200
    assert admin_client.get("/static/css/admin.css").status_code == 200
    assert admin_client.get("/static/images/admin-icons.svg").status_code == 200


@pytest.mark.parametrize("criteria", [
    {"status": "ADMIN"}, {"q": "a" * 101}, {"page": ""}, {"page": "texte"},
    {"page": "0"}, {"page": "-1"}, {"page": "9" * 20},
])
def test_invalid_criteria_are_rejected_before_listing(admin_client, forbid_listing, criteria):
    assert_admin_page_denied(admin_client.get(ADMIN_URL, query_string=criteria), 400)


def test_filtered_pages_keep_global_counts_and_links(app, admin_client):
    with app.app_context():
        db.session.add_all([
            User(username=f"Helper{number:02}", email=f"helper{number:02}@example.invalid",
                 password_hash="Synthetic-Page-Secret", is_active=number != 0,
                 created_at=datetime(2026, 12, 3))
            for number in range(12)
        ])
        db.session.add(User(username="Other", email="other@example.invalid", password_hash="Synthetic-Other"))
        db.session.commit()

    criteria = {"q": "  HELPER  ", "status": "active"}
    first = admin_client.get(ADMIN_URL, query_string=criteria)
    last = admin_client.get(ADMIN_URL, query_string={**criteria, "page": "999999999"})
    assert first.status_code == last.status_code == 200
    first_html, last_html = (response.get_data(as_text=True) for response in (first, last))
    for html, displayed, current, direction, target in (
        (first_html, 10, 1, "next", "2"), (last_html, 1, 2, "prev", "1"),
    ):
        assert findall(r"<dd>(\d+)</dd>", html) == ["13", "12", "1"]
        assert f"Affichage de {displayed} sur 11 comptes trouvés" in html
        assert f'<span aria-current="page">Page {current} sur 2</span>' in html
        assert '<option value="active" selected>' in html
        assert 'value="HELPER"' in html
        tags = PageTags(html).tags
        links = {attrs["rel"]: attrs["href"] for tag, attrs in tags if tag == "a" and "rel" in attrs}
        assert links.keys() == {direction}
        assert parse_qs(urlsplit(links[direction]).query) == {"q": ["HELPER"], "status": ["active"], "page": [target]}
        assert "Helper00" not in html and "Other" not in html and "Synthetic-Page-Secret" not in html
    assert "Helper11" in first_html and "Helper01" not in first_html
    assert "Helper01" in last_html and "Helper11" not in last_html


def test_search_without_results_provides_reset_and_keeps_counters(admin_client, user):
    response = admin_client.get(ADMIN_URL, query_string={"q": "Aucun 'compte' %_"})
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert findall(r"<dd>(\d+)</dd>", html) == ["1", "1", "0"]
    assert "Aucun compte ne correspond à votre recherche." in html
    assert "Aucun compte utilisateur enregistré." not in html
    assert 'href="/admin/">Réinitialiser les filtres</a>' in html


def test_user_data_and_search_are_escaped_and_inactive_filter_is_retained(app, admin_client):
    with app.app_context():
        db.session.add(User(username="<b>O'Reilly</b>", email="escape@example.invalid",
                            password_hash="Synthetic-Escape-Hash", is_active=False))
        db.session.commit()

    response = admin_client.get(ADMIN_URL, query_string={"q": "<b>O'Reilly</b>", "status": "inactive"})
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "<b>O'Reilly</b>" not in html
    assert "&lt;b&gt;O&#39;Reilly&lt;/b&gt;" in html
    assert "escape@example.invalid" in html and "Synthetic-Escape-Hash" not in html
    assert '<option value="inactive" selected>' in html
    assert "Non activée" in html and "Désactivé" in html


def test_database_failure_has_a_generic_response(admin_client, monkeypatch):
    def fail(**criteria):
        raise SQLAlchemyError("Synthetic-Private-SQL-Detail")

    monkeypatch.setattr(routes, "list_user_accounts", fail)
    response = admin_client.get(ADMIN_URL)
    html = response.get_data(as_text=True)

    assert response.status_code == 500
    assert "Une erreur interne est survenue." in html
    assert "Synthetic-Private-SQL-Detail" not in html and "Aucun compte" not in html
    assert response.headers["Cache-Control"] == "no-store"
