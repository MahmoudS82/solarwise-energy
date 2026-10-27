"""Display-only Frankfurter v2 snapshots. Authoritative project money stays THB."""
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from threading import Lock
from math import isfinite
from email.utils import parsedate_to_datetime

import httpx

from .scenarios import encode, now

ENDPOINT = 'https://api.frankfurter.dev/v2/rates'
PARAMS = {'base': 'USD', 'quotes': 'THB,EGP', 'expand': 'providers'}
CURRENCIES = ('THB', 'EGP', 'USD')


def cross_rate(rates, source, target):
    if source not in CURRENCIES or target not in CURRENCIES:
        raise ValueError('Unsupported display currency')
    a, b = Decimal(str(rates[source])), Decimal(str(rates[target]))
    if not a.is_finite() or not b.is_finite() or a <= 0 or b <= 0:
        raise ValueError('Positive finite rates are required')
    return b/a


def convert(amount, rates, source='THB', target='THB', rounded=False):
    if amount is None:
        return None
    value = Decimal(str(amount))*cross_rate(rates, source, target)
    return float(value.quantize(Decimal('.01'), rounding=ROUND_HALF_UP) if rounded else value)


class FXService:
    def __init__(self, store, client=None, clock=None):
        self.store, self.client = store, client
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.lock = Lock()
        with store.connection() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS fx_snapshots (
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL, raw BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS fx_state (
                    id INTEGER PRIMARY KEY CHECK(id=1), next_attempt TEXT NOT NULL, error TEXT);
            ''')

    def load(self, ident):
        with self.store.connection() as db:
            row = db.execute('SELECT * FROM fx_snapshots WHERE id=?', (ident,)).fetchone()
        if not row:
            raise ValueError('FX snapshot not found')
        payload = json.loads(row['payload'])
        if ident != 'fx-'+sha256(encode(payload).encode()).hexdigest() or sha256(bytes(row['raw'])).hexdigest() != payload['response_sha256']:
            raise ValueError('Stored FX snapshot failed integrity validation')
        return payload

    def expired(self, payload):
        current = self.clock()
        return (current-datetime.fromisoformat(payload['retrieved_at']) >= timedelta(hours=24)
                or (current.date()-date.fromisoformat(payload['rate_date'])).days > 4)

    def snapshot(self, ident=None):
        with self.lock:
            if ident:
                payload = self.load(ident)
                return {'id': ident, **payload, 'status': 'stale' if self.expired(payload) else 'cached', 'error': None, 'pinned': True}
            with self.store.connection() as db:
                row = db.execute('SELECT id FROM fx_snapshots ORDER BY rowid DESC LIMIT 1').fetchone()
                state = db.execute('SELECT * FROM fx_state WHERE id=1').fetchone()
            cached, corrupt = None, None
            if row:
                try: cached = self.load(row['id'])
                except ValueError as exc: corrupt = str(exc)
            current = self.clock()
            backoff_until = current+timedelta(minutes=20)
            if state and current < datetime.fromisoformat(state['next_attempt']):
                if cached:
                    return {'id':row['id'], **cached, 'status':'stale' if state['error'] or self.expired(cached) else 'cached', 'error':state['error'], 'pinned':False}
                return {'id':None, 'status':'unavailable', 'error':corrupt or state['error'] or 'No valid cached FX data', 'pinned':False}
            try:
                if self.client:
                    response = self.client.get(ENDPOINT, params=PARAMS)
                else:
                    with httpx.Client(timeout=httpx.Timeout(15, connect=5)) as client:
                        response = client.get(ENDPOINT, params=PARAMS)
                if response.status_code != 200:
                    retry = response.headers.get('Retry-After')
                    if retry:
                        try:
                            candidate = current+timedelta(seconds=int(retry)) if retry.isdigit() else parsedate_to_datetime(retry)
                            backoff_until = max(backoff_until,candidate)
                        except (ValueError,TypeError,OverflowError):
                            pass  # Invalid provider header never removes the local backoff.
                    raise ValueError(f'FX provider HTTP {response.status_code}; cached rates only, no substituted provider')
                current = self.clock()
                rows = response.json()
                if not isinstance(rows,list) or len(rows) != 2:
                    raise ValueError('FX response must contain exactly THB and EGP quotes')
                rates, dates, contributors = {'USD':1.0}, set(), {}
                for item in rows:
                    currency = item['quote']
                    if item['base'] != 'USD' or currency not in ('THB','EGP') or currency in rates:
                        raise ValueError('Unexpected or duplicate FX quote/base')
                    value = Decimal(str(item['rate']))
                    if not value.is_finite() or value <= 0 or not isfinite(float(value)):
                        raise ValueError('FX rates must be positive finite numbers')
                    observed = date.fromisoformat(item['date'])
                    if observed > current.date() or (current.date()-observed).days > 4:
                        raise ValueError('FX observation is future-dated or older than the four-day freshness allowance')
                    rates[currency] = float(value)
                    dates.add(observed.isoformat())
                    contributors[currency] = item.get('providers', [])
                if len(dates) != 1 or set(rates) != set(CURRENCIES):
                    raise ValueError('A complete same-date THB/EGP/USD snapshot is required; no mixed dates')
                if any(not isfinite(float(cross_rate(rates,'THB',currency))) or float(cross_rate(rates,'THB',currency)) <= 0 for currency in CURRENCIES):
                    raise ValueError('FX cross rates exceed supported finite display precision')
                payload = {'provider':'Frankfurter v2 (blended daily rates)', 'provider_url':'https://frankfurter.dev/',
                           'endpoint':ENDPOINT, 'parameters':PARAMS, 'base_currency':'USD', 'rates':rates,
                           'rate_date':dates.pop(), 'update_timestamp_precision':'date_only; provider does not supply intraday publication time',
                           'retrieved_at':current.isoformat(), 'contributors':contributors,
                           'response_sha256':sha256(response.content).hexdigest(),
                           'basis':'Current-rate display conversion; not historical accounting, a transaction quote or a future FX forecast'}
                ident = 'fx-'+sha256(encode(payload).encode()).hexdigest()
                with self.store.connection() as db:
                    db.execute('INSERT OR IGNORE INTO fx_snapshots VALUES (?,?,?)',(ident,encode(payload),response.content))
                    db.execute('INSERT OR REPLACE INTO fx_state VALUES (1,?,NULL)',((current+timedelta(hours=24)).isoformat(),))
                return {'id':ident, **payload, 'status':'fresh','error':None,'pinned':False}
            except (httpx.RequestError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
                error = f'FX unavailable: {exc}'
                with self.store.connection() as db:
                    db.execute('INSERT OR REPLACE INTO fx_state VALUES (1,?,?)',(backoff_until.isoformat(),error))
                if cached:
                    return {'id':row['id'], **cached,'status':'stale','error':error,'pinned':False}
                return {'id':None,'status':'unavailable','error':error,'pinned':False}

    def display(self, currency, ident=None):
        if currency not in CURRENCIES:
            raise ValueError('Unsupported display currency')
        if currency == 'THB':
            return {'requested_currency':'THB','currency':'THB','thb_rate':1.,'snapshot':None,'status':'native',
                    'message':'Authoritative project currency; inputs and calculations remain THB'}
        snapshot = self.snapshot(ident)
        usable = snapshot['id'] is not None
        if usable:
            snapshot['thb_display_rates'] = {c:float(cross_rate(snapshot['rates'],'THB',c)) for c in CURRENCIES}
        return {'requested_currency':currency,'currency':currency if usable else 'THB',
                'thb_rate':float(cross_rate(snapshot['rates'],'THB',currency)) if usable else 1.,
                'snapshot':snapshot,'status':snapshot['status'],
                'message':snapshot.get('basis') if usable else 'No valid FX cache. Display retained in THB. '+snapshot['error']}
