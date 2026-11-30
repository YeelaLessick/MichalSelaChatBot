"""Tests for the dashboard's sign-in and approved-email checks.

Run with: python -m pytest tests/test_dashboard_access.py
"""

import os
import sys
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "dashboard"))
import access_control as ac

APPROVED = "person@example.org"
AUTH = {key: "value" for key in ac._REQUIRED_AUTH_KEYS}


class Stopped(Exception):
    """Stands in for st.stop() ending the script."""


def signed_in(email=APPROVED, verified=True):
    return dict(is_logged_in=True, email=email, email_verified=verified)


@pytest.fixture
def run_gate(monkeypatch):
    def run(user, allowed=[APPROVED], auth=AUTH):
        access = {} if allowed is None else {"allowed_emails": allowed}
        fake_st = MagicMock()
        fake_st.secrets = {"auth": auth, "access": access}
        fake_st.user = user
        fake_st.stop.side_effect = Stopped
        monkeypatch.setattr(ac, "st", fake_st)
        ac.require_authorised_user()

    return run


def test_parse_cleans_emails_and_ignores_bad_values():
    values = ["  Person@Example.org ", "", "not an email", None, 5, [APPROVED]]
    assert ac.parse_allowed_emails(values) == {APPROVED}


def test_approved_user_passes_ignoring_case(run_gate):
    run_gate(signed_in("Person@Example.ORG"))


@pytest.mark.parametrize(
    "user",
    [
        dict(),
        signed_in("other@example.org"),
        signed_in("person@example.org.evil.com"),
        signed_in("xperson@example.org"),
        signed_in(""),
        signed_in(None),
        signed_in(verified=False),
        signed_in(verified="true"),
        dict(is_logged_in=True, email=APPROVED),
    ],
)
def test_unapproved_or_unverified_user_is_blocked(run_gate, user):
    with pytest.raises(Stopped):
        run_gate(user)


@pytest.mark.parametrize("allowed", [None, [], [""], {}, APPROVED])
def test_missing_empty_or_invalid_list_blocks_everyone(run_gate, allowed):
    with pytest.raises(Stopped):
        run_gate(signed_in(), allowed=allowed)


def test_missing_access_section_approves_nobody(monkeypatch):
    monkeypatch.setattr(ac, "st", MagicMock(secrets={}))
    assert ac.load_allowed_emails() == frozenset()


@pytest.mark.parametrize("missing", ac._REQUIRED_AUTH_KEYS)
def test_missing_sign_in_setting_blocks_everyone(run_gate, missing):
    auth = {key: value for key, value in AUTH.items() if key != missing}
    with pytest.raises(Stopped):
        run_gate(signed_in(), auth=auth)


def test_removed_user_is_blocked_on_the_next_run(run_gate):
    run_gate(signed_in())
    with pytest.raises(Stopped):
        run_gate(signed_in(), allowed=["other@example.org"])
