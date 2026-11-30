# Michal Sela – Extraction Statistics Dashboard

Interactive Streamlit dashboard that visualises conversation-extraction statistics from Postgres.

## Sections

| Section | What it shows |
|---|---|
| **Overview** | Total conversations, success/error counts, avg messages |
| **Conversations Over Time** | Daily bar chart of extractions |
| **Channel Distribution** | WhatsApp vs Bot Framework pie chart + avg messages per channel |
| **Demographics** | Caller gender pie chart, age distribution histogram |
| **Inquiry Analysis** | Top inquiry subjects, relationship to threat |
| **Referral Analysis** | Where callers were referred, whether they contacted the referral |
| **Outcome Metrics** | Good response rate, wants human callback rate |
| **Raw Data** | Expandable table of all extraction records |

## Prerequisites

- Python 3.10+
- A `.env` file in the project root (or Streamlit secrets) with Postgres settings:
  ```
  POSTGRES_HOST=your-server.postgres.database.azure.com
  POSTGRES_PORT=5432
  POSTGRES_DB=chatbot
  POSTGRES_USER=your_pg_user
  POSTGRES_PASSWORD=your_password
  POSTGRES_SSLMODE=require
  # Set to "true" to use Azure AD auth instead of a password.
  POSTGRES_USE_AAD=false
  ```

- Google sign-in and the approved email list, set up as described below

## Sign-in and Access

People sign in with their Google account. They can see the dashboard only if
Google has verified their email **and** it is in `allowed_emails` in the app's
secrets. If settings are missing, or the list is empty or invalid, nobody gets in.

### Managing access

Whoever manages the app's Streamlit secrets manages the list:

```toml
[access]
allowed_emails = ["person1@example.org", "person2@example.org"]
```

- List each person's main account email. Aliases and groups don't work.
- To remove someone, delete their email and save. Streamlit Cloud can take about
  a minute to apply changes. Ask them to reload, because anything already on
  their screen can stay there until they use or reload the dashboard.
- Require two-step verification for approved accounts.

### First-time setup

1. **Consent screen:** in Google Cloud, set up the Google Auth Platform. Use
   **Internal** if the project is in the organization of everyone who needs
   access. Otherwise, use **External**. While testing, add each person as a test
   user; publish the app before regular use.
2. **OAuth client:** create one of type **Web application**. Add
   `https://<your-app>.streamlit.app/oauth2callback` as an authorized redirect URI.
   For local use, also add `http://localhost:8501/oauth2callback`, preferably on a
   separate OAuth client.
3. **Streamlit Cloud:** in the app's **Settings > Secrets**, add the `[auth]` and
   `[access]` sections from
   [`secrets.toml.example`](../.streamlit/secrets.toml.example). Keep the existing
   Postgres, Azure and cost settings. Merge with any existing `[auth]` section
   (TOML doesn't allow two) and remove the old password.
4. **Test:** check that an approved account gets in and an unapproved one doesn't.

For local use, put the same sections in `.streamlit/secrets.toml` (ignored by Git)
and set `redirect_uri` to the localhost address. These settings can't come from
`.env`. Send secrets only through a secure channel, and never commit them.

### What this doesn't protect

This controls access to the dashboard only. Whoever manages the code or hosting
could change or bypass the check, and access to the database, logs and emails is
managed separately.

## Quick Start

```bash
# Install dependencies
pip install -r dashboard/requirements.txt

# Run the dashboard (from project root)
streamlit run dashboard/app.py
```

The dashboard opens at **http://localhost:8501** by default.

## Sidebar Filters

- **Date range** – filter extractions by timestamp
- **Channel** – filter by WhatsApp / Bot Framework
- **Refresh** – clears the 5-minute cache and reloads from Postgres
- **Sign out** – signs out of the dashboard

## Deployment

The dashboard runs on **Streamlit Community Cloud**, with `dashboard/app.py` as the
main file. Add the sign-in settings above before deploying this version;
without them, nobody can get in.

You can also deploy it as a standalone Azure App Service or Azure Container App.
There, the sign-in settings must be in a `secrets.toml` file; environment variables
alone won't work.

Streamlit's default port is `8501`; set the startup command to:

```
streamlit run dashboard/app.py --server.port 8000 --server.address 0.0.0.0
```

Alternatively, add it to the existing App Service as a secondary process using a custom startup script.
