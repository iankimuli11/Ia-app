# KIMZ AI CEO — Shopify starter MVP

A mobile-friendly Shopify dashboard for a beginner store owner. This release connects through Shopify OAuth and reads the latest 50 products and 50 orders. It provides basic inventory and fulfilment flags plus beginner-friendly guidance.

## Important limits

- This is a **read-only starter**, not an autonomous business owner or a fully AI-powered agent.
- It does not connect to CJ Dropshipping yet.
- It cannot edit products or prices, fulfil orders, issue refunds, contact customers, run ads, or spend money.
- Paid-order value is a snapshot of the latest returned orders, not lifetime revenue or profit.
- Do not give it write permissions until approval controls, audit logs, tests, backups and security reviews are implemented.

## What was fixed in this package

The HTML files are now in Flask's required `templates/` folder and the stylesheet is in `static/`, matching the paths used by `app.py`. An environment-variable example, Git ignore file and deployment start command are included.

## Requirements

- Python 3.10+
- A Shopify store you own or are authorised to manage
- A Shopify app created in the Shopify Dev Dashboard
- A public HTTPS host that supports Python and persistent private storage for the SQLite database

## Deploy

1. Upload this extracted project folder to a **private GitHub repository**. Do not upload `.env`, database files, access tokens or secrets.
2. Create a Python web service on a host that supports persistent storage. Attach a persistent private disk and set `DATABASE_PATH` to a file on that disk (for example `/var/data/kimz_ai.db`). Without persistent storage, the saved Shopify connection may be lost when the service restarts or redeploys.
3. Set the start command to `gunicorn app:app --bind 0.0.0.0:$PORT`.
4. Add these environment variables in the host dashboard:
   - `SHOPIFY_API_KEY` — Shopify app client ID.
   - `SHOPIFY_API_SECRET` — Shopify app client secret. Keep it private.
   - `APP_URL` — the exact public HTTPS address of this app, without a trailing slash.
   - `APP_PASSWORD` — a long, unique password for your KIMZ dashboard.
   - `FLASK_SECRET_KEY` — a long random secret used to secure sessions.
   - `SHOPIFY_API_VERSION` — `2026-10` (change only to a currently supported stable version if Shopify requires it).
   - `SHOPIFY_SCOPES` — `read_products,read_orders`.
   - `DATABASE_PATH` — path to the SQLite database on the persistent disk.
5. In Shopify Dev Dashboard, create an app named **KIMZ AI CEO**. Configure its app URL as your `APP_URL`.
6. Add this exact allowed redirect URL: `https://YOUR-APP-DOMAIN/oauth/callback` (replace with your real app domain).
7. Configure only the read scopes `read_products` and `read_orders` for this MVP.
8. Copy the Shopify client ID and secret into your hosting provider's private environment-variable settings. Never paste them into GitHub or chat.
9. Open your public app on your phone, sign in using `APP_PASSWORD`, enter your permanent store domain (for example `your-store.myshopify.com`), then approve access on Shopify.

Shopify developer setup: https://dev.shopify.com/dashboard

## Local testing

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Fill in the required values in .env before using the private dashboard.
python app.py
```

Local testing opens at `http://127.0.0.1:5000`. Shopify OAuth still requires a public HTTPS app URL. Do not expose Flask's development server directly to the internet.

## Security

Keep the app private and HTTPS-only. Use a strong unique dashboard password and session secret. Keep the database private and backed up. The OAuth access token is stored in SQLite; this MVP does not yet provide encryption at rest, multi-user isolation, full CSRF protection, rate limiting, security monitoring or production-grade recovery. Disconnecting removes the token from this app's database; uninstall/revoke the app in Shopify as well if you want to revoke Shopify access.
