"""
Dashboard access control: Google sign-in plus a list of approved emails.

Signing in only proves who someone is. Access is granted only when their
Google-verified email is also in [access].allowed_emails in Streamlit secrets.
If settings are missing or the list is empty or invalid, nobody gets in.
"""

from __future__ import annotations

from collections.abc import Mapping

import streamlit as st

_REQUIRED_AUTH_KEYS = (
    "redirect_uri",
    "cookie_secret",
    "client_id",
    "client_secret",
    "server_metadata_url",
)


def normalise_email(value: object) -> str:
    """Trim and lowercase an email so comparisons ignore case and whitespace."""
    return value.strip().lower() if isinstance(value, str) else ""


def parse_allowed_emails(values: object) -> frozenset[str]:
    """Normalise the approved emails. Anything other than a list approves nobody."""
    if not isinstance(values, list):
        return frozenset()
    emails = (normalise_email(value) for value in values)
    return frozenset(email for email in emails if "@" in email)


def is_authorised(user: Mapping, allowed_emails: frozenset[str]) -> bool:
    """Allow only a Google-verified email that exactly matches the approved list."""
    email = normalise_email(user.get("email"))
    # `is True`: a missing claim, or a string such as "false", must not pass.
    return bool(email) and user.get("email_verified") is True and email in allowed_emails


def _secrets_section(name: str) -> dict:
    try:
        section = st.secrets.get(name, {})
    except FileNotFoundError:
        return {}
    return dict(section) if isinstance(section, Mapping) else {}


def load_allowed_emails() -> frozenset[str]:
    """Read the approved emails from Streamlit secrets."""
    return parse_allowed_emails(_secrets_section("access").get("allowed_emails"))


def _logout_button(container, label: str) -> None:
    container.button(label, on_click=st.logout)


def require_authorised_user() -> None:
    """Stop the script unless the visitor is signed in and on the approved list.

    Must run on every rerun, before any data is loaded. The result is
    deliberately not kept in session state, so removing someone takes effect.
    """
    auth = _secrets_section("auth")
    if any(not auth.get(key) for key in _REQUIRED_AUTH_KEYS):
        st.error("Sign-in is not configured. Please contact the dashboard administrator.")
        st.stop()

    # A missing value counts as signed out.
    if st.user.get("is_logged_in") is not True:
        st.title("🔒 Dashboard Locked")
        st.caption("Sign in with your approved Google work account to continue.")
        st.button("Sign in with Google", type="primary", on_click=st.login)
        st.stop()

    if not is_authorised(st.user, load_allowed_emails()):
        st.title("🔒 Access not approved")
        st.error("This Google account is not approved to view the dashboard.")
        st.caption(f"Signed in as: {normalise_email(st.user.get('email')) or 'unknown'}")
        _logout_button(st, "Sign out and use another account")
        st.stop()


def render_account_controls() -> None:
    """Show the signed-in account and a sign-out button in the sidebar."""
    st.sidebar.caption(f"Signed in as: {normalise_email(st.user.get('email'))}")
    _logout_button(st.sidebar, "🔒 Sign out")
