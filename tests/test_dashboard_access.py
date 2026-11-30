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
MANAGER = "manager@example.org"
LIMITED = "limited@example.org"
AUTH = {key: "value" for key in ac._REQUIRED_AUTH_KEYS}


class Stopped(Exception):
    """Stands in for st.stop() ending the script."""


def signed_in(email=APPROVED, verified=True):
    return dict(is_logged_in=True, email=email, email_verified=verified)


@pytest.fixture
def run_gate(monkeypatch):
    def run(user, viewers=frozenset({APPROVED}), managers=[MANAGER], auth=AUTH, limited=[LIMITED]):
        access = {"limited_emails": limited}
        if managers is not None:
            access["admin_emails"] = managers
        fake_st = MagicMock()
        fake_st.secrets = {"auth": auth, "access": access}
        fake_st.user = user
        fake_st.stop.side_effect = Stopped
        failed = isinstance(viewers, Exception)
        loader = MagicMock(
            side_effect=viewers if failed else None,
            return_value=None if failed else viewers,
        )
        monkeypatch.setattr(ac, "st", fake_st)
        monkeypatch.setattr(ac, "_load_viewer_emails", loader)
        return ac.require_authorised_user(MagicMock())

    return run


def test_parse_cleans_emails_and_ignores_bad_values():
    values = ["  Person@Example.org ", "", "not an email", None, 5, [APPROVED]]
    assert ac.parse_allowed_emails(values) == {APPROVED}


def test_approved_user_passes_ignoring_case(run_gate):
    assert run_gate(signed_in("Person@Example.ORG")) is True


def test_managers_get_full_access_and_limited_users_do_not(run_gate):
    assert run_gate(signed_in(MANAGER)) is True
    assert run_gate(signed_in("Limited@Example.org")) is False


def test_limited_access_takes_priority(run_gate):
    assert run_gate(signed_in(), limited=[APPROVED]) is False
    assert run_gate(signed_in(MANAGER), limited=[MANAGER]) is False
    assert not ac.is_manager(signed_in(MANAGER))


def test_limited_access_does_not_need_the_database(run_gate):
    assert run_gate(signed_in(LIMITED), viewers=RuntimeError("down")) is False


@pytest.mark.parametrize("limited", [None, [], {}, LIMITED])
def test_missing_or_invalid_limited_list_grants_nothing(run_gate, limited):
    with pytest.raises(Stopped):
        run_gate(signed_in(LIMITED), limited=limited)


def test_unverified_limited_user_is_blocked(run_gate):
    with pytest.raises(Stopped):
        run_gate(signed_in(LIMITED, verified=False))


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


def test_empty_viewer_list_blocks_viewers(run_gate):
    with pytest.raises(Stopped):
        run_gate(signed_in(), viewers=frozenset())


def test_database_error_blocks_viewers_but_not_managers(run_gate):
    error = RuntimeError("database unavailable")
    with pytest.raises(Stopped):
        run_gate(signed_in(), viewers=error)
    run_gate(signed_in(MANAGER), viewers=error)


@pytest.mark.parametrize("managers", [None, [], [""], {}, MANAGER])
def test_missing_empty_or_invalid_manager_list_has_no_managers(run_gate, managers):
    with pytest.raises(Stopped):
        run_gate(signed_in(MANAGER), managers=managers)


def test_unverified_manager_is_blocked(run_gate):
    with pytest.raises(Stopped):
        run_gate(signed_in(MANAGER, verified=False))


@pytest.mark.parametrize("missing", ac._REQUIRED_AUTH_KEYS)
def test_missing_sign_in_setting_blocks_everyone(run_gate, missing):
    auth = {key: value for key, value in AUTH.items() if key != missing}
    for email in (APPROVED, MANAGER):
        with pytest.raises(Stopped):
            run_gate(signed_in(email), auth=auth)


def test_removed_viewer_is_blocked_on_the_next_run(run_gate):
    run_gate(signed_in())
    with pytest.raises(Stopped):
        run_gate(signed_in(), viewers=frozenset({"other@example.org"}))


def test_old_allowed_emails_setting_grants_nothing(monkeypatch):
    secrets = {"access": {"allowed_emails": [APPROVED]}}
    monkeypatch.setattr(ac, "st", MagicMock(secrets=secrets))
    assert ac.load_manager_emails() == frozenset()
