#!/usr/bin/env python3
"""The NIKA window service: presence, transfers and the sealing of every window (specification sections 5 to 9).

It keeps the timechain of engine/core.py and does, every 60 seconds, what section 6 describes:
- presence: a signed-in Telegram account binds one Ed25519 presence key (/bind, the session of server/auth.py); during
  a window the key's heartbeat (/beat) is accepted and answered with the operator's signed receipt;
- transfers: a key sends units to another key (/move), signed over the recipient, the amount and its new sent total;
  the transfer is shown at once with a signed receipt and is sealed in the window it arrived in;
- at the close of window n: the commitment (n, set_root) is signed and published before the beacon round; when the
  round is out the window is drawn and sealed by the reference program, and the record's hash is signed;
- an outage changes no rule: on its return the missed windows are sealed with empty sets and their pots carried.
Everything public is written under DATA/pub, which nginx serves as /chain/: chain.jsonl, sets.jsonl, commits.jsonl,
sigs.jsonl and operator.json. Before G the service answers but no window exists.
Environment: NIKA_OPERATOR_SEED (hex, 32 bytes, made once on the server), NIKA_DATA, NIKA_ENGINE_PORT, and those of
server/auth.py, whose sessions it reads; NIKA_REHEARSAL_G moves the clock for a rehearsal chain, never the main one.
"""
import json, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import nacl.exceptions
import nacl.signing

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.environ.get("NIKA_AUTH_DIR", os.path.join(os.path.dirname(HERE), "server")))
import core  # noqa: E402
from auth import opened  # noqa: E402  the session of the sign-in service

DATA = os.environ.get("NIKA_DATA", "/var/lib/nika")
PUB = os.path.join(DATA, "pub")
PORT = int(os.environ.get("NIKA_ENGINE_PORT", "8798"))
OPERATOR = nacl.signing.SigningKey(bytes.fromhex(os.environ["NIKA_OPERATOR_SEED"]))
if os.environ.get("NIKA_REHEARSAL_G"):
    core.G = int(os.environ["NIKA_REHEARSAL_G"])
LIMIT = 4096
P = core.P


def sign(statement):
    return OPERATOR.sign(statement).signature.hex()


def valid(key, statement, sig):
    try:
        nacl.signing.VerifyKey(bytes.fromhex(key)).verify(statement, bytes.fromhex(sig))
        return True
    except (ValueError, TypeError, nacl.exceptions.BadSignatureError):
        return False


def units(x):
    """An amount in units, sent as a decimal string (units pass 2^53, beyond the exact numbers of JSON in JS); None
    unless it is 1 to 2^63 - 1."""
    x = str(x) if type(x) in (int, str) else ""
    return int(x) if x.isdigit() and len(x) < 20 and int(x) in range(1, 2**63) else None


def lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def append(path, item):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(item, sort_keys=True, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())


class Ledger:
    """The state between the sealed chain and the window still open: bindings, presence and offered transfers."""

    def __init__(self):
        os.makedirs(PUB, exist_ok=True)
        self.lock = threading.Lock()
        self.chain = core.Chain(os.path.join(PUB, "chain.jsonl"), os.path.join(PUB, "sets.jsonl"))
        self.key_of, self.owner = {}, {}
        for b in lines(os.path.join(DATA, "binds.jsonl")):
            self.key_of[b["tg"]], self.owner[b["key"]] = b["key"], b["tg"]
        self.present, self.offers = {}, {}
        for p in lines(os.path.join(DATA, "presence.jsonl")):
            if p["n"] > self.chain.head:
                self.present.setdefault(p["n"], set()).add(p["key"])
        for m in lines(os.path.join(DATA, "moves.jsonl")):
            if m["n"] > self.chain.head:
                self.offers.setdefault(m["n"], []).append(tuple(m["move"]))
        with open(os.path.join(PUB, "operator.json"), "w") as f:
            json.dump({"key": OPERATOR.verify_key.encode().hex(), "G": core.G, "delta": core.DELTA,
                       "beacon": core.DRAND}, f)

    def pending(self, key):
        """Units the key has offered to send in windows not yet sealed, and its sent total after them."""
        out = sum(m[2] for ms in self.offers.values() for m in ms if m[0] == key)
        return out, self.chain.sent.get(key, 0) + out

    # ---- requests ----

    def bind(self, user, key):
        tg = int(user["id"])
        with self.lock:
            have = self.key_of.get(tg)
            if have:
                return (200, {"key": have}) if have == key else (409, {"error": "account bound", "key": have})
            if key in self.owner:
                return 409, {"error": "key bound"}
            append(os.path.join(DATA, "binds.jsonl"), {"tg": tg, "key": key, "t": int(time.time())})
            self.key_of[tg], self.owner[key] = key, tg
            return 200, {"key": key}

    def beat(self, key, n, sig):
        now = core.window_at(int(time.time()))
        if n != now or not n:
            return 409, {"error": "not this window", "n": now}
        if key not in self.owner:
            return 403, {"error": "key not bound"}
        if not valid(key, core.beat_statement(n), sig):
            return 403, {"error": "signature"}
        with self.lock:
            if key not in self.present.setdefault(n, set()):
                append(os.path.join(DATA, "presence.jsonl"), {"n": n, "key": key})
                self.present[n].add(key)
        return 200, {"n": n, "key": key, "receipt": sign(core.receipt_statement(n, key))}

    def send(self, src, dst, amount, sent, sig):
        n = core.window_at(int(time.time()))
        if not n:
            return 409, {"error": "the clock has not started"}
        if src not in self.owner or dst not in self.owner or src == dst:
            return 403, {"error": "keys"}
        if not valid(src, core.move_statement(dst, amount, sent), sig):
            return 403, {"error": "signature"}
        with self.lock:
            out, total = self.pending(src)
            free = self.chain.balance(src) - out
            if amount > free or sent != total + amount:
                return 409, {"error": "balance or sent total", "balance": str(free), "sent": str(total)}
            offer = (src, dst, amount, sent)
            append(os.path.join(DATA, "moves.jsonl"), {"n": n, "move": list(offer), "sig": sig})
            self.offers.setdefault(n, []).append(offer)
        return 200, {"n": n, "move": list(offer),
                     "receipt": sign(core.move_statement(dst, amount, sent) + bytes.fromhex(src))}

    def state(self, key=None):
        now = int(time.time())
        n = core.window_at(now)
        with self.lock:
            out = {"now": now, "G": core.G, "n": n, "head": self.chain.head,
                   "present": len(self.present.get(n, ())),
                   "last": self.chain.records[-1] if self.chain.records else None}
            if n:
                out["open"], out["close"] = core.bounds(n)
                if self.chain.head == n - 1:
                    out["pot"] = str(P["reward"](n, core.FIRST) + self.chain.carry)
            if key:
                o, total = self.pending(key)
                out["me"] = {"balance": str(self.chain.balance(key) - o), "weight": str(self.chain.weight(key)),
                             "sent": str(total), "here": key in self.present.get(n, ()), "bound": key in self.owner}
            return out

    # ---- the clock ----

    def close(self, n):
        """Commit, wait for the beacon round, draw and seal window n, the next after the head."""
        with self.lock:
            members = sorted(self.present.get(n, ()))
            offered = list(self.offers.get(n, []))
        c = self.chain.commitment(n, members)
        c["t"] = int(time.time())
        c["sig"] = sign(core.commit_statement(n, c["set_root"]))
        append(os.path.join(PUB, "commits.jsonl"), c)
        while True:
            wait = core.round_time(c["round"]) - time.time()
            if wait > 0:
                time.sleep(wait + 0.3)
            try:
                seed = core.beacon(c["round"])
                break
            except Exception as e:
                print("beacon %d not yet: %s" % (c["round"], type(e).__name__), flush=True)
                time.sleep(2)
        with self.lock:
            body = self.chain.seal(members, seed, offered)
            self.present.pop(n, None)
            self.offers.pop(n, None)
        append(os.path.join(PUB, "sigs.jsonl"),
               {"n": n, "hash": body["hash"], "sig": sign(core.record_statement(body["hash"]))})
        print("window %d sealed: L %d, winner %s, pot %d" % (n, body["L"], body["winner"][:12] or "-",
                                                             body["reward"] + body["carry_in"]), flush=True)

    def clock(self):
        """Seal every window once it has closed; before G, wait for the clock to start."""
        while True:
            try:
                now = time.time()
                n, cur = self.chain.head + 1, core.window_at(int(now))
                if cur > n:
                    self.close(n)
                elif not cur:
                    time.sleep(max(0.2, min(60.0, core.G - now)))
                else:
                    time.sleep(max(0.2, core.bounds(n)[1] - now + 0.05))
            except Exception as e:
                print("clock:", type(e).__name__, e, flush=True)
                time.sleep(5)


LEDGER = None


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "nika", ""

    def log_message(self, *args):
        pass

    def reply(self, code, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path != "/state":
            return self.reply(404, {"error": "not found"})
        key = (parse_qs(u.query).get("key") or [""])[0]
        self.reply(200, LEDGER.state(key if core.is_key(key) else None))

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(size)) if size in range(1, LIMIT) else None
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self.reply(400, {"error": "body"})
        try:
            if self.path == "/bind":
                user = opened(str(body.get("token", "")), "session")
                if not user or not core.is_key(body.get("key")):
                    return self.reply(401, {"error": "not signed in"})
                return self.reply(*LEDGER.bind(user, body["key"]))
            if self.path == "/beat":
                if not core.is_key(body.get("key")) or type(body.get("n")) is not int:
                    return self.reply(400, {"error": "body"})
                return self.reply(*LEDGER.beat(body["key"], body["n"], str(body.get("sig", ""))))
            if self.path == "/move":
                a, s = units(body.get("amount")), units(body.get("sent"))
                if not (core.is_key(body.get("from")) and core.is_key(body.get("to")) and a and s):
                    return self.reply(400, {"error": "body"})
                return self.reply(*LEDGER.send(body["from"], body["to"], a, s, str(body.get("sig", ""))))
        except Exception as e:
            print("request:", type(e).__name__, e, flush=True)
            return self.reply(500, {"error": "server"})
        self.reply(404, {"error": "not found"})


if __name__ == "__main__":
    LEDGER = Ledger()
    threading.Thread(target=LEDGER.clock, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
