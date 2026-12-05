#!/usr/bin/env python3
"""The NIKA window service: presence, transfers and the sealing of every window (specification sections 5 to 9).

It keeps the timechain of engine/core.py and does, every 60 seconds, what section 6 describes:
- presence and the game: a signed-in Telegram account has one Ed25519 presence key, kept here (/bind, the session of
  server/auth.py; the author's word 290: on our servers), so every device and address of the account plays as one;
  those playing a window are the keys with at least one unicorn in it; during a window the key's heartbeat (/beat) names its count of unicorns so far, accepted when it is
  within the cap of the moment (core.cap) and not below the count accepted before, and answered with the operator's
  signed receipt of that count; the set of the window is the last accepted count of every key;
- transfers: a key sends units to another key (/move), signed over the recipient, the amount and its new sent total,
  and signing that sent total alone for the entitlement tree (core.sent_statement); the transfer is shown at once with
  a signed receipt and is sealed in the window it arrived in, its two signatures published with it;
- at the close of window n: the commitment (n, set_root) is signed and published before the beacon round; when the
  round is out the window is drawn and sealed by the reference program, and the record's hash is signed;
- settlement (section 8): at the seal of every epoch's last window the entitlement root is added to roots.jsonl, the
  message the anchor carries to the minter on TON, and /proof gives a key its leaf and path under the last root;
- an outage changes no rule: on its return the missed windows are sealed with empty sets and release nothing.
Everything public is written under DATA/pub, which nginx serves as /chain/: chain.jsonl, sets.jsonl, moves.jsonl,
commits.jsonl, sigs.jsonl, roots.jsonl and operator.json. Before G the service answers but no window exists.
Environment: NIKA_OPERATOR_SEED (hex, 32 bytes, made once on the server), NIKA_DATA, NIKA_ENGINE_PORT, and those of
server/auth.py, whose sessions it reads; NIKA_REHEARSAL_G moves the clock for a rehearsal chain or the testnet (its
operator.json then says "net": "test"), never the main one; NIKA_EPOCH shortens the epoch of a rehearsal.
"""
import json, os, secrets, sys, threading, time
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
SEEDS = os.path.join(DATA, "seeds.jsonl")   # the accounts' keys: private to this service (0600), never under PUB
PORT = int(os.environ.get("NIKA_ENGINE_PORT", "8798"))
OPERATOR = nacl.signing.SigningKey(bytes.fromhex(os.environ["NIKA_OPERATOR_SEED"]))
if os.environ.get("NIKA_REHEARSAL_G"):
    core.G = int(os.environ["NIKA_REHEARSAL_G"])
    core.EPOCH = int(os.environ.get("NIKA_EPOCH") or core.EPOCH)
LIMIT = 4096
LAST = 60                       # the most sealed windows the explorer lists at once
P = core.P


def sign(statement):
    return OPERATOR.sign(statement).signature.hex()


def valid(key, statement, sig):
    try:
        nacl.signing.VerifyKey(bytes.fromhex(key)).verify(statement, bytes.fromhex(sig))
        return True
    except (ValueError, TypeError, nacl.exceptions.BadSignatureError):
        return False


def key_of(seed):
    """The public key of a 32-byte seed in hex, or None."""
    try:
        return nacl.signing.SigningKey(bytes.fromhex(seed)).verify_key.encode().hex() if len(seed) == 64 else None
    except (ValueError, TypeError):
        return None


def playing(here):
    """Those playing a window: the keys with at least one unicorn in it, as the draw counts them."""
    return sum(1 for c in here.values() if c)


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


def keep(path, item):
    """append, to a file only this service reads."""
    os.close(os.open(path, os.O_CREAT, 0o600))
    os.chmod(path, 0o600)
    append(path, item)


class Ledger:
    """The state between the sealed chain and the window still open: bindings, presence and offered transfers."""

    def __init__(self):
        os.makedirs(PUB, exist_ok=True)
        self.lock = threading.Lock()
        self.chain = core.Chain(os.path.join(PUB, "chain.jsonl"), os.path.join(PUB, "sets.jsonl"),
                                os.path.join(PUB, "moves.jsonl"))
        self.key_of, self.owner = {}, {}
        for b in lines(os.path.join(DATA, "binds.jsonl")):
            self.key_of[b["tg"]], self.owner[b["key"]] = b["key"], b["tg"]
        self.seed_of = {x["tg"]: x["seed"] for x in lines(SEEDS)}
        roots = lines(os.path.join(PUB, "roots.jsonl"))
        if roots != self.chain.roots[:len(roots)]:
            raise ValueError("a published entitlement root is not the chain's")
        for root in self.chain.roots[len(roots):]:
            append(os.path.join(PUB, "roots.jsonl"), root)
        self.present, self.offers, self.signed = {}, {}, {}   # present[n] = {key: the last accepted count}
        for p in lines(os.path.join(DATA, "presence.jsonl")):
            if p["n"] > self.chain.head:
                had = self.present.setdefault(p["n"], {})
                had[p["key"]] = max(had.get(p["key"], 0), p.get("count", 0))
        for m in lines(os.path.join(DATA, "moves.jsonl")):
            if m["n"] > self.chain.head:
                self.offers.setdefault(m["n"], []).append(tuple(m["move"]))
                self.signed[(m["move"][0], m["move"][3])] = (m["sig"], m.get("sentsig", ""))
        with open(os.path.join(PUB, "operator.json"), "w") as f:
            json.dump({"key": OPERATOR.verify_key.encode().hex(), "G": core.G, "delta": core.DELTA,
                       "beacon": core.DRAND, "epoch": core.EPOCH, "net": "test" if os.environ.get("NIKA_REHEARSAL_G") else "main"}, f)

    def pending(self, key):
        """Units the key has offered to send in windows not yet sealed, and its sent total after them."""
        out = sum(m[2] for ms in self.offers.values() for m in ms if m[0] == key)
        return out, self.chain.sent.get(key, 0) + out

    # ---- requests ----

    def bind(self, user, seed=""):
        """The account's one key, to every device and address signed in to it -- the Mini App, a browser, a mirror. A
        device that made its own key before gives it once (seed) and it stays the account's; an account without a key
        gets one made here; an account bound to a key no device gave back is bound anew, that key keeping its coins."""
        tg = int(user["id"])
        with self.lock:
            if tg not in self.seed_of:
                given = key_of(seed)
                s = seed if given and self.owner.get(given, tg) == tg and self.key_of.get(tg, given) == given \
                    else secrets.token_hex(32)
                k = key_of(s)
                if self.key_of.get(tg) != k:
                    append(os.path.join(DATA, "binds.jsonl"), {"tg": tg, "key": k, "t": int(time.time())})
                    self.key_of[tg], self.owner[k] = k, tg
                keep(SEEDS, {"tg": tg, "seed": s})
                self.seed_of[tg] = s
            return 200, {"key": self.key_of[tg], "seed": self.seed_of[tg]}

    def beat(self, key, n, count, sig):
        t = time.time()
        now = core.window_at(int(t))
        if n != now or not n:
            return 409, {"error": "not this window", "n": now}
        if key not in self.owner:
            return 403, {"error": "key not bound"}
        if not valid(key, core.beat_statement(n, count), sig):
            return 403, {"error": "signature"}
        with self.lock:
            had = self.present.setdefault(n, {})
            if count > core.cap(n, t) or count < had.get(key, 0):
                return 409, {"error": "count", "n": n, "count": had.get(key, 0), "cap": core.cap(n, t)}
            if key not in had or count != had[key]:
                append(os.path.join(DATA, "presence.jsonl"), {"n": n, "key": key, "count": count})
                had[key] = count
            top, present = max(had.values()), playing(had)
        return 200, {"n": n, "key": key, "count": count, "top": top, "present": present,
                     "receipt": sign(core.receipt_statement(n, key, count))}

    def send(self, src, dst, amount, sent, sig, sentsig):
        n = core.window_at(int(time.time()))
        if not n:
            return 409, {"error": "the clock has not started"}
        if src not in self.owner or dst not in self.owner or src == dst:
            return 403, {"error": "keys"}
        if not (valid(src, core.move_statement(dst, amount, sent), sig)
                and valid(src, core.sent_statement(core.G, sent), sentsig)):
            return 403, {"error": "signature"}
        with self.lock:
            out, total = self.pending(src)
            free = self.chain.balance(src) - out
            if amount > free or sent != total + amount:
                return 409, {"error": "balance or sent total", "balance": str(free), "sent": str(total)}
            offer = (src, dst, amount, sent)
            append(os.path.join(DATA, "moves.jsonl"), {"n": n, "move": list(offer), "sig": sig, "sentsig": sentsig})
            self.offers.setdefault(n, []).append(offer)
            self.signed[(src, sent)] = (sig, sentsig)
        return 200, {"n": n, "move": list(offer),
                     "receipt": sign(core.move_statement(dst, amount, sent) + bytes.fromhex(src))}

    def state(self, key=None):
        t = time.time()
        now = int(t)
        n = core.window_at(now)
        with self.lock:
            here = self.present.get(n, {})
            out = {"now": now, "t": round(t, 3), "G": core.G, "W": core.W, "taps": core.TAPS, "n": n,
                   "head": self.chain.head, "present": playing(here), "accounts": len(self.key_of),
                   "top": max(here.values(), default=0),
                   "last": self.chain.records[-1] if self.chain.records else None}
            if n:
                out["open"], out["close"] = core.bounds(n)
                out["reward"] = str(P["reward"](n, core.FIRST))
            if key:
                o, total = self.pending(key)
                mine = here.get(key, 0)
                out["me"] = {"balance": str(self.chain.balance(key) - o), "weight": str(P["weight"](mine) if mine else 0),
                             "sent": str(total), "here": key in here, "count": here.get(key, 0),
                             "bound": key in self.owner}
            return out

    def windows(self, last):
        """The last sealed windows, newest first, for the page's explorer: each record's draw (seed, counts and
        winner), its reward, paid when it has a winner, and its close, amounts as decimal strings. The page re-runs the
        draw of a window from its counts alone; the whole chain is checked by verify.py from /chain/ alone."""
        with self.lock:
            out = []
            for r in reversed(self.chain.records[-last:]):
                counts = self.chain.sets[r["n"] - 1]
                out.append({"n": r["n"], "close": core.bounds(r["n"])[1], "L": r["L"], "seed": r["seed"],
                            "winner": r["winner"], "reward": str(r["reward"]), "moves": len(r["moves"]),
                            "hash": r["hash"], "top": max(counts.values(), default=0), "counts": counts})
            return {"G": core.G, "head": self.chain.head, "windows": out}

    def history(self, key, last):
        """The movements of a key, newest first, for the wallet: the windows it won, the NIKA it received and sent in
        sealed windows (each with its window and close), and its transfers still waiting for their window's seal; and
        its unicorns (word 360): their total over the sealed windows and the windows it played -- at least one unicorn,
        as playing() and the draw count them, not a heartbeat of 0 -- each with its count and whether it won, read from
        the sets of the chain, their one owner."""
        with self.lock:
            unicorns = sum(c.get(key, 0) for c in self.chain.sets)
            played = [{"n": r["n"], "count": self.chain.sets[r["n"] - 1][key], "won": r["winner"] == key,
                       "close": core.bounds(r["n"])[1]}
                      for r in reversed(self.chain.records) if self.chain.sets[r["n"] - 1].get(key)][:last]
            out = []
            for n in sorted(self.offers, reverse=True):
                for m in reversed(self.offers[n]):
                    if key in (m[0], m[1]):
                        out.append({"n": n, "kind": "sent" if m[0] == key else "received", "peer": m[1] if m[0] == key else m[0],
                                    "amount": str(m[2]), "close": core.bounds(n)[1], "sealed": False})
            for r in reversed(self.chain.records):
                if len(out) >= last:
                    break
                close = core.bounds(r["n"])[1]
                for m in reversed(r["moves"]):
                    if key in (m[0], m[1]):
                        out.append({"n": r["n"], "kind": "sent" if m[0] == key else "received",
                                    "peer": m[1] if m[0] == key else m[0], "amount": str(m[2]), "close": close, "sealed": True})
                if r["winner"] == key:
                    out.append({"n": r["n"], "kind": "won", "peer": "", "amount": str(r["reward"]), "close": close,
                                "sealed": True})
            return {"key": key, "items": out[:last], "unicorns": unicorns, "played": played}

    def proof(self, key):
        """The key's leaf and path under the last entitlement root, for its claim on TON; amounts as decimal strings."""
        with self.lock:
            if not self.chain.tree:
                return 404, {"error": "no root yet"}
            root, leaves, levels = self.chain.tree
            at = [j for j, leaf in enumerate(leaves) if leaf[0] == key]
            if not at:
                return 404, {"error": "no leaf", "root": root}
            p = core.ent_proof(levels, leaves, at[0])
            p.update(received=str(p["received"]), sent=str(p["sent"]), path=[[h, str(s)] for h, s in p["path"]])
            return 200, {"root": dict(root, total=str(root["total"])), "leaf": p}

    # ---- the clock ----

    def close(self, n):
        """Commit, wait for the beacon round, draw and seal window n, the next after the head."""
        with self.lock:
            members = dict(self.present.get(n, {}))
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
            body = self.chain.seal(members, seed, offered, self.signed)
            self.present.pop(n, None)
            for m in self.offers.pop(n, []):
                self.signed.pop((m[0], m[3]), None)
            root = self.chain.tree[0] if self.chain.tree else None
        if root and root["n"] == n:
            append(os.path.join(PUB, "roots.jsonl"), root)
        append(os.path.join(PUB, "sigs.jsonl"),
               {"n": n, "hash": body["hash"], "sig": sign(core.record_statement(body["hash"]))})
        print("window %d sealed: L %d, winner %s, released %d" % (n, body["L"], body["winner"][:12] or "-",
                                                                  body["reward"] if body["winner"] else 0), flush=True)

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
        q = parse_qs(u.query)
        if u.path == "/windows":
            last = (q.get("last") or ["10"])[0]
            return self.reply(200, LEDGER.windows(min(int(last), LAST) if last.isdigit() and int(last) else 10))
        key = (q.get("key") or [""])[0]
        if u.path == "/proof":
            if not core.is_key(key):
                return self.reply(400, {"error": "key"})
            return self.reply(*LEDGER.proof(key))
        if u.path == "/history":
            last = (q.get("last") or ["30"])[0]
            if not core.is_key(key):
                return self.reply(400, {"error": "key"})
            return self.reply(200, LEDGER.history(key, min(int(last), LAST) if last.isdigit() and int(last) else 30))
        if u.path != "/state":
            return self.reply(404, {"error": "not found"})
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
                if not user:
                    return self.reply(401, {"error": "not signed in"})
                return self.reply(*LEDGER.bind(user, str(body.get("seed", ""))))
            if self.path == "/beat":
                c = body.get("count", 0)
                if not core.is_key(body.get("key")) or type(body.get("n")) is not int or type(c) is not int \
                        or c not in range(core.TAPS * core.W + 1):
                    return self.reply(400, {"error": "body"})
                return self.reply(*LEDGER.beat(body["key"], body["n"], c, str(body.get("sig", ""))))
            if self.path == "/move":
                a, s = units(body.get("amount")), units(body.get("sent"))
                if not (core.is_key(body.get("from")) and core.is_key(body.get("to")) and a and s):
                    return self.reply(400, {"error": "body"})
                return self.reply(*LEDGER.send(body["from"], body["to"], a, s, str(body.get("sig", "")),
                                               str(body.get("sentsig", ""))))
        except Exception as e:
            print("request:", type(e).__name__, e, flush=True)
            return self.reply(500, {"error": "server"})
        self.reply(404, {"error": "not found"})


if __name__ == "__main__":
    LEDGER = Ledger()
    threading.Thread(target=LEDGER.clock, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
