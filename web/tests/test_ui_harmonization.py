"""UI contracts; real responsive layout is checked separately in a browser."""
from html.parser import HTMLParser

import pytest
from flask import render_template_string
from wtforms import Form, PasswordField


class Elements(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def by_id(self, identifier):
        matches = [attrs for _, attrs in self.tags if attrs.get("id") == identifier]
        assert len(matches) == 1
        return matches[0]


@pytest.mark.parametrize("fixture_name", ["client", "user_client", "admin_client"])
def test_shared_home_navigation_and_keyboard_target(request, fixture_name):
    response = request.getfixturevalue(fixture_name).get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    page = Elements(html)
    assert page.by_id("main-content")["tabindex"] == "-1"
    assert any(tag == "a" and attrs.get("href") == "#main-content"
               and "skip-link" in attrs.get("class", "").split() for tag, attrs in page.tags)
    assert [attrs["href"] for tag, attrs in page.tags
            if tag == "a" and attrs.get("aria-current") == "page"] == ["/"]
    assert "Évaluation simulée à cette étape" in html
    assert "Random Forest" in html
    assert "'unsafe-inline'" not in response.headers["Content-Security-Policy"]


@pytest.mark.parametrize("help_id", [None, "password-help"])
def test_field_errors_are_linked_without_revealing_password(app, help_id):
    class ExampleForm(Form):
        password = PasswordField("Mot de passe", render_kw={"aria-describedby": help_id} if help_id else {})

    with app.test_request_context():
        form = ExampleForm()
        form.password.data = "Synthetic-Not-To-Be-Rendered-337!"
        form.password.errors = ["Erreur de validation de test."]
        html = render_template_string(
            '{% from "components/forms.html" import render_field %}'
            '{{ render_field(form.password, reveal=true) }}', form=form)
    page = Elements(html)
    field = page.by_id("password")
    assert field["type"] == "password"
    assert field["value"] == ""
    assert field["aria-invalid"] == "true"
    assert field["aria-describedby"].split() == ([help_id] if help_id else []) + ["password-errors"]
    assert "field-error" in page.by_id("password-errors")["class"].split()
    assert "Synthetic-Not-To-Be-Rendered-337!" not in html
    assert any(tag == "button" and attrs.get("aria-controls") == "password"
               and attrs.get("type") == "button" for tag, attrs in page.tags)


def test_admin_table_has_keyboard_access_and_scroll_help(admin_client):
    response = admin_client.get("/admin/")
    assert response.status_code == 200
    page = Elements(response.get_data(as_text=True))
    page.by_id("admin-table-help")
    region = next(attrs for tag, attrs in page.tags if tag == "div" and
                  "admin-table-scroll" in attrs.get("class", "").split())
    assert region["role"] == "region"
    assert region["tabindex"] == "0"
    assert region["aria-describedby"] == "admin-table-help"
    assert region["aria-labelledby"] == "admin-accounts-title"
