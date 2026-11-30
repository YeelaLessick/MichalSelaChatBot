"""Tests for the dashboard's Manage access page.

They run the real page in Streamlit's test tool, with the database replaced by
an in-memory list. Run with: python -m pytest tests/test_dashboard_access_page.py
"""

import os
import sys
from datetime import datetime, timezone

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "dashboard"))
import access_control as ac
import access_page
import access_store

MANAGER = "manager@example.org"
VIEWER = "viewer@example.org"
LIMITED = "limited@example.org"
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)

SCRIPT = """
import streamlit as st
from access_control import render_account_controls, require_authorised_user
from access_page import render_access_page

require_authorised_user(None)
render_account_controls()
if render_access_page(None):
    st.stop()
st.write("CALLER DATA")
"""


class FakeStore:
    def __init__(self):
        self.users = {VIEWER: MANAGER}
        self.log = []

    def load_users(self, connect):
        return [
            {"email": email, "added_by": by, "added_at": NOW}
            for email, by in sorted(self.users.items())
        ]

    def load_log(self, connect):
        return [
            {"changed_at": NOW, "action": action, "email": email, "changed_by": by}
            for action, email, by in reversed(self.log)
        ]

    def add_user(self, connect, email, changed_by):
        if email in self.users:
            return False
        self.users[email] = changed_by
        self.log.append(("added", email, changed_by))
        return True

    def remove_user(self, connect, email, changed_by):
        if self.users.pop(email, None) is None:
            return False
        self.log.append(("removed", email, changed_by))
        return True


@pytest.fixture
def store(monkeypatch):
    fake = FakeStore()
    monkeypatch.setattr(access_store, "ensure_schema", lambda connect: None)
    for name in ("load_users", "load_log", "add_user", "remove_user"):
        monkeypatch.setattr(access_store, name, getattr(fake, name))
    ac.clear_viewer_cache()
    yield fake
    ac.clear_viewer_cache()


@pytest.fixture
def open_app(monkeypatch, store):
    def open_as(email):
        user = {"is_logged_in": True, "email": email, "email_verified": True}
        monkeypatch.setattr(st, "user", user)
        app = AppTest.from_string(SCRIPT, default_timeout=20)
        app.secrets["auth"] = {key: "x" for key in ac._REQUIRED_AUTH_KEYS}
        app.secrets["access"] = {"admin_emails": [MANAGER], "limited_emails": [LIMITED]}
        return app.run()

    return open_as


def button(app, label):
    return next(b for b in app.button if b.label == label)


def labels(app):
    return [b.label for b in app.button]


def shows_caller_data(app):
    return any("CALLER DATA" in m.value for m in app.markdown)


def open_page(open_app):
    app = open_app(MANAGER)
    assert shows_caller_data(app)
    button(app, "👥 Manage access").click().run()
    assert not app.exception and not shows_caller_data(app)
    return app


def submit_email(app, email):
    app.text_input[0].set_value(email)
    button(app, "Add").click().run()
    assert not app.exception


def test_viewer_sees_dashboard_but_not_the_page(open_app):
    app = open_app(VIEWER)
    assert shows_caller_data(app)
    assert "👥 Manage access" not in labels(app)


def test_viewer_cannot_open_the_page_with_session_state(open_app):
    app = open_app(VIEWER)
    app.session_state[access_page._PAGE_OPEN] = True
    app.run()
    assert "Add" not in labels(app)


def test_limited_user_cannot_open_the_page(open_app):
    app = open_app(LIMITED)
    assert "👥 Manage access" not in labels(app)
    app.session_state[access_page._PAGE_OPEN] = True
    app.run()
    assert "Add" not in labels(app)


def test_limited_user_is_not_listed_and_cannot_be_added(open_app, store):
    app = open_page(open_app)
    assert LIMITED not in [t.value for t in app.text]
    submit_email(app, LIMITED)
    assert LIMITED not in store.users and store.log == []


def test_manager_adds_a_viewer(open_app, store):
    app = open_page(open_app)
    submit_email(app, "  New@Example.org ")
    assert store.log == [("added", "new@example.org", MANAGER)]
    assert "new@example.org now has access." in [s.value for s in app.success]
    assert shows_caller_data(open_app("new@example.org"))


@pytest.mark.parametrize(
    "email", ["", "name", "a@b", "a@example.org, b@example.org", "a b@example.org", MANAGER]
)
def test_invalid_emails_and_managers_are_not_added(open_app, store, email):
    submit_email(open_page(open_app), email)
    assert store.users == {VIEWER: MANAGER} and store.log == []


def test_removal_needs_confirmation_and_applies_right_away(open_app, store):
    assert shows_caller_data(open_app(VIEWER))  # also caches the viewer list
    app = open_page(open_app)

    button(app, "Remove").click().run()
    assert VIEWER in store.users
    button(app, "Cancel").click().run()
    assert access_page._PENDING_REMOVAL not in app.session_state
    app.run()  # the test tool keeps old elements after st.rerun(); this clears them
    assert VIEWER in store.users and "Yes, remove" not in labels(app)

    button(app, "Remove").click().run()
    button(app, "Yes, remove").click().run()
    assert not app.exception
    assert store.log == [("removed", VIEWER, MANAGER)]
    assert not shows_caller_data(open_app(VIEWER))


@pytest.mark.parametrize("new_managers", [[], ["other@example.org"]])
def test_former_manager_cannot_use_an_open_page(open_app, store, new_managers):
    app = open_page(open_app)
    button(app, "Remove").click().run()
    app.secrets["access"] = {"admin_emails": new_managers}
    button(app, "Yes, remove").click().run()
    assert VIEWER in store.users and store.log == []
    assert not shows_caller_data(app)


def test_former_manager_who_is_a_viewer_cannot_add(open_app, store):
    store.users[MANAGER] = "other@example.org"
    app = open_page(open_app)
    app.secrets["access"] = {"admin_emails": ["other@example.org"]}
    submit_email(app, "new@example.org")
    assert "new@example.org" not in store.users
    assert shows_caller_data(app) and "👥 Manage access" not in labels(app)


def test_database_error_shows_a_safe_message(open_app, monkeypatch):
    def fail(connect):
        raise RuntimeError("host=private-server")

    monkeypatch.setattr(access_store, "ensure_schema", fail)
    app = open_page(open_app)
    assert "private-server" not in app.error[0].value
    assert "RuntimeError" in app.error[0].value
