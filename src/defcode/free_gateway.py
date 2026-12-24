"""WSGI gateway for a sponsored Helium Code Free AI deployment."""

import hashlib
import hmac
import json
import os
import sqlite3
import time
from contextlib import closing
from http import HTTPStatus

from defcode.free_ai import GatewayError, MODELS, events, request

DEFAULT_WINDOWS = (("five_hours", 18000, 900000), ("week", 604800, 20000000))


class Ledger:
    def __init__(self, path, windows, day_budget):
        self.path = path
        self.windows = windows
        self.day_budget = day_budget
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS usage (account TEXT, window TEXT, start INTEGER, tokens INTEGER, PRIMARY KEY(account, window, start))")

    def periods(self, now):
        for name, seconds, limit in self.windows:
            # Anchor weeks at Monday 00:00 UTC.
            origin = 345600 if name == "week" else 0
            start = now - (now - origin) % seconds
            yield name, start, start + seconds, limit

    @staticmethod
    def used(db, account, name, start):
        row = db.execute("SELECT tokens FROM usage WHERE account=? AND window=? AND start=?", (account, name, start)).fetchone()
        return row[0] if row else 0

    @staticmethod
    def charge(db, key, amount):
        db.execute("""INSERT INTO usage VALUES (?, ?, ?, ?)
                      ON CONFLICT(account, window, start) DO UPDATE SET tokens=tokens+excluded.tokens""", (*key, amount))

    def status(self, account, now):
        with closing(sqlite3.connect(self.path)) as db:
            return {name: {"used": used, "limit": limit, "remaining": max(0, limit - used), "reset_at": end}
                    for name, start, end, limit in self.periods(now)
                    for used in [self.used(db, account, name, start)]}

    def reserve(self, account, now, amount):
        windows = [(account, name, start, limit) for name, start, _, limit in self.periods(now)]
        windows.append(("*", "day", now // 86400 * 86400, self.day_budget))
        with closing(sqlite3.connect(self.path, isolation_level="IMMEDIATE")) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for owner, name, start, limit in windows:
                if self.used(db, owner, name, start) + amount > limit:
                    return name, []
            keys = [(owner, name, start) for owner, name, start, _ in windows]
            for key in keys:
                self.charge(db, key, amount)
            return None, keys

    def reconcile(self, keys, delta):
        with closing(sqlite3.connect(self.path)) as db, db:
            for key in keys:
                self.charge(db, key, delta)


class Gateway:
    def __init__(self, *, ledger, upstream_key, accounts, upstream="https://openrouter.ai/api/v1"):
        self.ledger = ledger
        self.upstream_key = upstream_key
        self.accounts = accounts
        self.upstream = upstream.rstrip("/")
        self.models = (0, ())

    def account(self, environ):
        value = environ.get("HTTP_AUTHORIZATION", "")
        if not value.startswith("Bearer ") or len(value) > 1024:
            return None
        digest = hashlib.sha256(value[7:].encode()).hexdigest()
        return next((account for account, allowed in self.accounts.items()
                     if hmac.compare_digest(digest, allowed)), None)

    def available(self):
        expires, known = self.models
        if time.monotonic() >= expires:
            with request(self.upstream + "/models", token=self.upstream_key) as response:
                catalog = json.load(response)["data"]
            advertised = {item["id"] for item in catalog}
            known = tuple(model for model in MODELS if model in advertised)
            self.models = (time.monotonic() + 300, known)
        return known

    def __call__(self, env, start_response):
        def reply(code, content):
            start_response(f"{code} {HTTPStatus(code).phrase}", [("Content-Type", "application/json"), ("Cache-Control", "no-store")])
            return [json.dumps(content).encode()]

        def error(code, message, **extra):
            return reply(code, {"error": {"message": message}, **extra})

        account = self.account(env)
        if account is None:
            return error(401, "A Helium Code gateway invitation is required.")
        path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
        now = int(time.time())
        if (path, method) == ("/v1/usage", "GET"):
            return reply(200, self.ledger.status(account, now))
        if (path, method) == ("/v1/models", "GET"):
            try:
                known = self.available()
            except (GatewayError, ValueError, KeyError, TypeError):
                return error(503, "Upstream catalog unavailable.")
            return reply(200, {"data": [{"id": model} for model in known],
                               "unavailable": [model for model in MODELS if model not in known]})
        if (path, method) != ("/v1/chat/completions", "POST"):
            return error(404, "Unknown gateway route.")
        try:
            length = int(env.get("CONTENT_LENGTH") or "0")
            if not 0 < length <= 131072:
                return error(413, "Request must be between 1 and 131072 bytes.")
            body = json.loads(env["wsgi.input"].read(length))
            messages = body["messages"]
            max_tokens = body.get("max_tokens", 2048)
            model = body.get("model", "auto")
            if type(max_tokens) is not int or not 1 <= max_tokens <= 8192:
                raise ValueError
            if not isinstance(messages, list) or not 1 <= len(messages) <= 64:
                raise ValueError
            for message in messages:
                if message["role"] not in {"system", "user", "assistant"} or not isinstance(message["content"], str):
                    raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError):
            return error(400, "Invalid chat messages or token budget. Free AI accepts text messages.")
        try:
            known = self.available()
        except (GatewayError, ValueError, KeyError, TypeError):
            return error(503, "Upstream catalog unavailable.")
        if model == "auto" and known:
            model = known[0]
        if model not in known:
            return error(422, "Requested model is unavailable.")
        messages = [{"role": m["role"], "content": m["content"]} for m in messages]
        # Reserve conservatively before any simultaneous request can spend the same budget.
        reserve = length + 64 * len(messages) + max_tokens + 256
        blocked, keys = self.ledger.reserve(account, now, reserve)
        if blocked:
            return error(429, f"Insufficient quota in {blocked}.", window=blocked, usage=self.ledger.status(account, now))
        try:
            upstream = request(self.upstream + "/chat/completions", token=self.upstream_key,
                               data={"model": model, "messages": messages, "max_tokens": max_tokens,
                                     "stream": True, "stream_options": {"include_usage": True}})
        except GatewayError as exc:
            if exc.status in {400, 401, 403, 404, 422, 429}:
                self.ledger.reconcile(keys, -reserve)
            return error(503, "Upstream inference unavailable.")
        start_response("200 OK", [("Content-Type", "text/event-stream"), ("Cache-Control", "no-store"),
                                  ("X-Accel-Buffering", "no"), ("X-DefCode-Model", model)])
        return self.stream(upstream, keys, reserve)

    def stream(self, upstream, keys, reserve):
        try:
            with upstream:
                for event in events(upstream):
                    if event != b"[DONE]":
                        parsed = json.loads(event)
                        usage = parsed.get("usage")
                        if isinstance(usage, dict):
                            total = usage.get("total_tokens")
                            if type(total) is int and total > 0:
                                self.ledger.reconcile(keys, total - reserve)
                                reserve = total
                    yield b"data: " + event.replace(b"\n", b"\ndata: ") + b"\n\n"
                    if event == b"[DONE]":
                        return
        except (GatewayError, OSError, ValueError, AttributeError):
            yield b'data: {"error":{"message":"Upstream stream interrupted."}}\n\n'


def create_app():
    accounts = json.loads(os.environ["DEFCODE_ACCOUNT_HASHES"])
    if not isinstance(accounts, dict) or not accounts or "*" in accounts or any(
        not isinstance(value, str) or len(value) != 64 for value in accounts.values()
    ) or len(set(accounts.values())) != len(accounts):
        raise ValueError("Configure a unique SHA-256 invitation hash per account.")
    windows = [(name, seconds, int(os.environ.get("DEFCODE_" + name.upper() + "_TOKENS", default)))
               for name, seconds, default in DEFAULT_WINDOWS]
    budget = int(os.environ["DEFCODE_DAILY_GLOBAL_TOKENS"])
    if budget <= 0 or any(limit <= 0 for _, _, limit in windows):
        raise ValueError("Quota limits must be positive.")
    return Gateway(ledger=Ledger(os.environ["DEFCODE_USAGE_DB"], windows, budget),
                   upstream_key=os.environ["OPENROUTER_API_KEY"], accounts=accounts)
