"""
The "Manage access" page, where managers add and remove dashboard viewers.

Don't make changes in button callbacks, st.dialog or st.fragment: Streamlit can
run those without first rerunning the sign-in and manager checks.
"""

from __future__ import annotations

import logging
import re
from zoneinfo import ZoneInfo

import streamlit as st

import access_store
from access_control import (
    clear_viewer_cache,
    current_email,
    is_manager,
    load_limited_emails,
    load_manager_emails,
    normalise_email,
)

logger = logging.getLogger(__name__)

_ISRAEL_TZ = ZoneInfo("Asia/Jerusalem")
_EMAIL_PATTERN = re.compile(r"[a-z0-9._%+'-]+@[a-z0-9-]+(\.[a-z0-9-]+)+")
_MAX_EMAIL_LENGTH = 254

_PAGE_OPEN = "access_page_open"
_PENDING_REMOVAL = "access_pending_removal"
_MESSAGE = "access_message"


def is_valid_email(email: str) -> bool:
    return len(email) <= _MAX_EMAIL_LENGTH and bool(_EMAIL_PATTERN.fullmatch(email))


def _format_time(value) -> str:
    return value.astimezone(_ISRAEL_TZ).strftime("%Y-%m-%d %H:%M")


def _rerun_with_message(message: str) -> None:
    st.session_state[_MESSAGE] = message
    st.session_state.pop(_PENDING_REMOVAL, None)
    st.rerun()


def _render_add_form(connect) -> None:
    st.subheader("Add someone")
    with st.form("access-add", clear_on_submit=True):
        entered = st.text_input("Google account email", placeholder="name@example.org")
        submitted = st.form_submit_button("Add", type="primary")
    st.caption(
        "Check the spelling: whoever owns this Google account will be able to see "
        "caller data. Use the person's main account email, not an alias or a group."
    )
    if not submitted:
        return

    email = normalise_email(entered)
    if not is_valid_email(email):
        st.error("Enter one full email address, such as name@example.org.")
    elif email in load_limited_emails():
        # Limited access takes priority, so adding them here would do nothing.
        st.info(f"Access for {email} is set in the app settings and can't be changed here.")
    elif email in load_manager_emails():
        st.info(f"{email} is a manager and already has access.")
    else:
        added = access_store.add_user(connect, email, current_email())
        clear_viewer_cache()
        _rerun_with_message(
            f"{email} now has access." if added else f"{email} already had access."
        )


def _render_people(connect) -> None:
    st.subheader("People with access")
    for email in sorted(load_manager_emails() - load_limited_emails()):
        st.markdown("**Manager** (can't be removed here)")
        st.text(email)

    users = access_store.load_users(connect)
    if not users:
        st.info("Nobody else has been added yet.")

    for user in users:
        email = user["email"]
        details, action = st.columns([4, 1])
        details.text(email)
        details.caption("Added " + _format_time(user["added_at"]))
        if action.button("Remove", key=f"access-remove-{email}"):
            st.session_state[_PENDING_REMOVAL] = email

        if st.session_state.get(_PENDING_REMOVAL) == email:
            st.warning("Remove this person's access to the dashboard?")
            confirm, cancel = st.columns(2)
            if confirm.button("Yes, remove", key=f"access-confirm-{email}", type="primary"):
                removed = access_store.remove_user(connect, email, current_email())
                clear_viewer_cache()
                _rerun_with_message(
                    f"{email} no longer has access."
                    if removed
                    else f"{email} had already been removed."
                )
            if cancel.button("Cancel", key=f"access-cancel-{email}"):
                st.session_state.pop(_PENDING_REMOVAL, None)
                st.rerun()


def _render_log(connect) -> None:
    with st.expander("Recent changes"):
        rows = [
            {
                "Time (Israel)": _format_time(entry["changed_at"]),
                "Change": entry["action"],
                "Person": entry["email"],
                "Changed by": entry["changed_by"],
            }
            for entry in access_store.load_log(connect)
        ]
        if rows:
            st.dataframe(rows, width="stretch", hide_index=True)
        else:
            st.caption("No changes yet.")


def render_access_page(connect) -> bool:
    """Show the page if a manager has opened it. Returns True if it was shown.

    Must be called after require_authorised_user(). Managers are checked again
    here on every rerun, before any change is made.
    """
    if not is_manager(st.user):
        return False

    page_open = st.session_state.get(_PAGE_OPEN, False)
    label = "← Back to dashboard" if page_open else "👥 Manage access"
    if st.sidebar.button(label):
        st.session_state[_PAGE_OPEN] = not page_open
        st.session_state.pop(_PENDING_REMOVAL, None)
        st.rerun()
    if not page_open:
        return False

    st.title("👥 Manage access")
    message = st.session_state.pop(_MESSAGE, None)
    if message:
        st.success(message)

    try:
        access_store.ensure_schema(connect)
        _render_add_form(connect)
        _render_people(connect)
        _render_log(connect)
    except Exception as exc:
        # Log only the type: database errors can include emails or connection details.
        logger.error("Manage access page failed (%s)", type(exc).__name__)
        st.error(
            "The access list couldn't be loaded or saved. Reload the page and check "
            "the list before trying again. If this keeps happening, ask technical "
            "support to check the database setup in dashboard/README.md "
            f"({type(exc).__name__})."
        )
    return True
