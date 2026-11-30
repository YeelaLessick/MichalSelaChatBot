-- People approved to view the dashboard. Managers are set in Streamlit secrets.
CREATE TABLE dashboard_access_users (
    email    TEXT PRIMARY KEY,
    added_by TEXT NOT NULL,
    added_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Who added or removed whom, and when.
CREATE TABLE dashboard_access_log (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    action     TEXT NOT NULL CHECK (action IN ('added', 'removed')),
    email      TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
