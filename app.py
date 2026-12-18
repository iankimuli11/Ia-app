import os, re, hmac, hashlib, secrets, sqlite3, time, json
from urllib.parse import urlencode, urlparse
from flask import Flask, render_template, request, redirect, url_for, session, flash
import requests
from dotenv import load_dotenv

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY') or 'development-only-change-this-key'
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=os.getenv('APP_URL', '').startswith('https://'))
DB = os.getenv('DATABASE_PATH', 'kimz_ai.db')
API_VERSION = os.getenv('SHOPIFY_API_VERSION', '2026-10')
SCOPES = os.getenv('SHOPIFY_SCOPES', 'read_products,read_orders')


def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with db() as con:
        con.execute('''CREATE TABLE IF NOT EXISTS shop (
            id INTEGER PRIMARY KEY CHECK(id=1), domain TEXT NOT NULL,
            access_token TEXT NOT NULL, installed_at INTEGER NOT NULL)''')


def valid_shop(domain):
    return bool(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]*\.myshopify\.com', domain or ''))


def config_ready():
    return bool(os.getenv('SHOPIFY_API_KEY') and os.getenv('SHOPIFY_API_SECRET') and os.getenv('APP_URL'))


def get_shop():
    with db() as con:
        return con.execute('SELECT * FROM shop WHERE id=1').fetchone()


def shopify_graphql(query, variables=None):
    shop = get_shop()
    if not shop:
        raise RuntimeError('Connect your Shopify store first.')
    endpoint = f"https://{shop['domain']}/admin/api/{API_VERSION}/graphql.json"
    response = requests.post(endpoint, json={'query': query, 'variables': variables or {}},
        headers={'X-Shopify-Access-Token': shop['access_token'], 'Content-Type': 'application/json'}, timeout=25)
    response.raise_for_status()
    payload = response.json()
    if payload.get('errors'):
        raise RuntimeError(str(payload['errors'])[:600])
    return payload.get('data', {})


def verify_shopify_hmac(params, secret):
    supplied = params.get('hmac', '')
    message_items = [(k, v) for k, v in params.items() if k not in ('hmac', 'signature')]
    message = '&'.join(f'{k}={v}' for k, v in sorted(message_items))
    digest = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, supplied)


@app.before_request
def require_owner_login():
    allowed = {'login', 'static'}
    if request.endpoint not in allowed and not session.get('owner_logged_in'):
        return redirect(url_for('login', next=request.path))


@app.route('/login', methods=['GET', 'POST'])
def login():
    password = os.getenv('APP_PASSWORD', '')
    if not password:
        return render_template('login.html', setup_missing=True)
    if request.method == 'POST':
        if hmac.compare_digest(request.form.get('password', ''), password):
            session.clear()
            session['owner_logged_in'] = True
            next_path = request.args.get('next', '')
            # Only allow local paths; never redirect a successful login to an external site.
            if not next_path.startswith('/') or next_path.startswith('//'):
                next_path = url_for('index')
            return redirect(next_path)
        flash('Incorrect app password.', 'error')
    return render_template('login.html', setup_missing=False)


@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/')
def index():
    shop = get_shop()
    stats = None
    insights = []
    error = None
    if shop:
        try:
            stats = load_dashboard()
            insights = build_insights(stats)
        except Exception as exc:
            error = str(exc)
    return render_template('index.html', shop=shop, stats=stats, insights=insights, error=error,
                           config_ready=config_ready(), app_url=os.getenv('APP_URL', ''))


def load_dashboard():
    query = '''query KimzOverview {
      products(first: 50, sortKey: UPDATED_AT, reverse: true) {
        edges { node { id title status totalInventory variants(first: 10) { edges { node { price } } } } }
      }
      orders(first: 50, sortKey: CREATED_AT, reverse: true) {
        edges { node { id name createdAt displayFinancialStatus displayFulfillmentStatus
          totalPriceSet { shopMoney { amount currencyCode } } } }
      }
    }'''
    data = shopify_graphql(query)
    products = [e['node'] for e in data.get('products', {}).get('edges', [])]
    orders = [e['node'] for e in data.get('orders', {}).get('edges', [])]
    currency = 'store currency'
    paid_total = 0.0
    paid_orders = 0
    pending_fulfilment = 0
    for order in orders:
        money = order.get('totalPriceSet', {}).get('shopMoney', {})
        currency = money.get('currencyCode') or currency
        if order.get('displayFinancialStatus') == 'PAID':
            paid_total += float(money.get('amount') or 0)
            paid_orders += 1
        if order.get('displayFulfillmentStatus') in ('UNFULFILLED', 'PARTIALLY_FULFILLED'):
            pending_fulfilment += 1
    low_stock = [p for p in products if isinstance(p.get('totalInventory'), int) and p['totalInventory'] <= 5]
    return {'products': products, 'orders': orders, 'product_count': len(products),
            'order_count': len(orders), 'paid_total': paid_total, 'paid_orders': paid_orders,
            'pending_fulfilment': pending_fulfilment, 'low_stock': low_stock, 'currency': currency}


def build_insights(s):
    tips = []
    if not s['products']:
        tips.append(('Add your first product', 'Your catalogue looks empty in the latest 50 products. Start with one product you can reliably source.'))
    if s['pending_fulfilment']:
        tips.append(('Check fulfilment', f"{s['pending_fulfilment']} of the latest {s['order_count']} orders appear unfulfilled or partly fulfilled. Check payment and supplier status before dispatch."))
    if s['low_stock']:
        names = ', '.join(p['title'] for p in s['low_stock'][:3])
        tips.append(('Review low stock', f"These products show 5 or fewer units: {names}. Confirm supplier availability before advertising them."))
    if not s['orders']:
        tips.append(('No recent orders found', 'This view checks up to 50 latest orders. Confirm your store is receiving traffic and that checkout and payments are configured.'))
    if s['orders'] and s['paid_orders'] == 0:
        tips.append(('Review payment status', 'No paid orders were found in the latest 50. Check payment settings and any pending or failed orders.'))
    tips.append(('Protect your cash', 'Before changing prices, calculate product cost + shipping + payment fees + advertising + refunds. Revenue is not profit.'))
    tips.append(('Beginner rule', 'Do not buy stock, issue refunds, change prices or spend on ads automatically. Verify the numbers and approve high-impact actions yourself.'))
    return tips


@app.route('/connect', methods=['POST'])
def connect():
    if not config_ready():
        flash('The app owner must configure the Shopify API key, secret and public APP_URL first.', 'error')
        return redirect(url_for('index'))
    domain = request.form.get('shop', '').strip().lower()
    if not valid_shop(domain):
        flash('Enter your Shopify domain in this format: your-store.myshopify.com', 'error')
        return redirect(url_for('index'))
    state = secrets.token_urlsafe(24)
    session['oauth_state'] = state
    session['oauth_shop'] = domain
    params = {'client_id': os.environ['SHOPIFY_API_KEY'], 'scope': SCOPES,
              'redirect_uri': os.environ['APP_URL'].rstrip('/') + '/oauth/callback', 'state': state}
    return redirect(f'https://{domain}/admin/oauth/authorize?{urlencode(params)}')


@app.route('/oauth/callback')
def oauth_callback():
    secret = os.getenv('SHOPIFY_API_SECRET', '')
    domain = request.args.get('shop', '')
    if not secret or not verify_shopify_hmac(request.args, secret):
        return 'Shopify verification failed. Please restart the connection.', 403
    if request.args.get('state') != session.get('oauth_state') or domain != session.get('oauth_shop'):
        return 'Security check failed. Please restart the connection.', 403
    if not valid_shop(domain) or not request.args.get('code'):
        return 'Invalid Shopify callback.', 400
    try:
        response = requests.post(f'https://{domain}/admin/oauth/access_token', json={
            'client_id': os.environ['SHOPIFY_API_KEY'], 'client_secret': secret,
            'code': request.args['code']}, timeout=25)
        response.raise_for_status()
        token = response.json()['access_token']
        with db() as con:
            con.execute('INSERT OR REPLACE INTO shop(id,domain,access_token,installed_at) VALUES(1,?,?,?)',
                        (domain, token, int(time.time())))
        session.pop('oauth_state', None); session.pop('oauth_shop', None)
        flash('Shopify connected. KIMZ AI is currently in read-only analysis mode.', 'success')
    except Exception as exc:
        flash(f'Connection failed: {str(exc)[:250]}', 'error')
    return redirect(url_for('index'))


@app.route('/disconnect', methods=['POST'])
def disconnect():
    with db() as con:
        con.execute('DELETE FROM shop WHERE id=1')
    flash('Store disconnected from this KIMZ AI installation.', 'success')
    return redirect(url_for('index'))


@app.route('/refresh', methods=['POST'])
def refresh():
    return redirect(url_for('index'))


@app.route('/guide')
def guide():
    return render_template('guide.html')


@app.errorhandler(429)
def too_many(_):
    return 'Too many requests. Try again shortly.', 429

init_db()
if __name__ == '__main__':
    app.run(host='127.0.0.1', port=int(os.getenv('PORT', '5000')), debug=False)
