"""
Dashboard access control: Google sign-in plus approved emails.

Signing in only proves who someone is. Access also needs a Google-verified
email that belongs to either:
- a manager, listed in [access].admin_emails in Streamlit secrets, or
- a viewer, whom managers add on the Manage access page (stored in Postgres), or
- a limited user, listed in [access].limited_emails in Streamlit secrets. They
  can't see conversations or individual records. This takes priority if the
  email is also a manager or a viewer.

If sign-in settings are missing, nobody gets in. If the viewer list can't be
loaded, only managers and limited users get in.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping

import streamlit as st

import access_store

logger = logging.getLogger(__name__)

# The longest a removed viewer can keep access if the cached list is out of date.
VIEWER_CACHE_SECONDS = 30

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


def load_manager_emails() -> frozenset[str]:
    """Read the managers' emails from Streamlit secrets."""
    return parse_allowed_emails(_secrets_section("access").get("admin_emails"))


def load_limited_emails() -> frozenset[str]:
    """Read the limited users' emails from Streamlit secrets."""
    return parse_allowed_emails(_secrets_section("access").get("limited_emails"))


@st.cache_data(ttl=VIEWER_CACHE_SECONDS, show_spinner=False)
def _load_viewer_emails(_connect) -> frozenset[str]:
    """Read the viewers' emails. Errors are raised, so failures are never cached."""
    return parse_allowed_emails([row["email"] for row in access_store.load_users(_connect)])


def clear_viewer_cache() -> None:
    """Make a change to the list apply on everyone's next rerun."""
    _load_viewer_emails.clear()


def current_email() -> str:
    return normalise_email(st.user.get("email"))


def is_manager(user: Mapping) -> bool:
    # Limited access takes priority, so a limited user is never a manager.
    managers = load_manager_emails() - load_limited_emails()
    return user.get("is_logged_in") is True and is_authorised(user, managers)


def _logout_button(container, label: str) -> None:
    container.button(label, on_click=st.logout)


def require_authorised_user(connect) -> bool:
    """Stop the script unless the visitor is signed in and approved.

    Returns True for full access (managers and viewers), or False for limited
    access. With limited access, the caller must not load or show conversations
    or individual records.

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

    # Check this first: limited access takes priority over the other roles.
    if is_authorised(st.user, load_limited_emails()):
        return False

    # Managers don't depend on the database, so they can't be locked out by it.
    if is_manager(st.user):
        return True

    try:
        viewer_emails = _load_viewer_emails(connect)
    except Exception as exc:
        # Log only the type: database errors can include connection details.
        logger.error("Could not load the dashboard viewer list (%s)", type(exc).__name__)
        st.error("Access could not be checked right now. Please try again later.")
        _logout_button(st, "Sign out")
        st.stop()

    if not is_authorised(st.user, viewer_emails):
        st.title("🔒 Access not approved")
        st.error("This Google account is not approved to view the dashboard.")
        st.caption(f"Signed in as: {current_email() or 'unknown'}")
        _logout_button(st, "Sign out and use another account")
        st.stop()

    return True


def render_account_controls() -> None:
    """Show the signed-in account and a sign-out button in the sidebar."""
    st.sidebar.caption(f"Signed in as: {current_email()}")
    _logout_button(st.sidebar, "🔒 Sign out")
