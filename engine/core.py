#!/usr/bin/env python3
"""The window engine of NIKA: the calendar of windows, the beacon of every draw and the sealing of the timechain
(specification sections 4 to 6). Every rule is the specification's: the release, the draw, the transfers and the seal
are the functions of its reference program (Appendix B), read through spec.py and called here, never repeated.

What this module adds is only what the reference program takes as given:
- the window of a moment and the moment of a window, from the genesis G of the parameter table;
- the beacon round of a window: the first drand quicknet round whose time is at least the close plus the delay;
- the beacon value of a round, fetched from drand and checked to be SHA-256 of the round's signature;
- the cap of the game: a count received t seconds after a window opens is at most TAPS (floor t + 1) (section 7);
- the chain itself: an append-only file of sealed records and one of the sets, verified whole on opening.
The signature of the operator and the BLS check of the beacon belong to the service, not to this core.
"""
import hashlib, json, os, sys, urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from spec import DRAND, reference, genesis  # noqa: E402  the one reader of the specification

P = reference()
W = P["W"]
TAPS = P["TAPS"]
FIRST = P["periods"](*genesis())
G = int(datetime(*genesis(), 1, tzinfo=timezone.utc).timestamp())
# the beacon delay is open in section 3 (decide 20 proposes two quicknet rounds); it enters the table when fixed
DELTA = 2 * DRAND["period"]
KEEP = 60                       # the windows whose opening balances the chain keeps for the page's explorer
BEACON = "https://api.drand.sh/%s/public/" % DRAND["chain"]


def window_at(t):
    """The window that holds the moment t (UTC seconds); 0 before the clock starts."""
    return (t - G) // W + 1 if t >= G else 0


def bounds(n):
    """(open, close) of window n: [G + (n - 1) W, G + n W)."""
    return G + (n - 1) * W, G + n * W


def cap(n, t):
    """The most unicorns a count of window n may hold at the moment t: T (floor(t - open) + 1), at most T W."""
    return TAPS * min(W, max(0, int(t - bounds(n)[0])) + 1)


def beacon_round(n, delay=DELTA):
    """The first beacon round whose time is at least the close of window n plus the delay (Definition 3)."""
    t = bounds(n)[1] + delay - DRAND["genesis"]
    return -(-t // DRAND["period"]) + 1


def round_time(r):
    return DRAND["genesis"] + (r - 1) * DRAND["period"]


def fetch_json(url):
    with urllib.request.urlopen(url, timeout=20) as f:
        return json.load(f)


def beacon(r, fetch=fetch_json):
    """The randomness of round r, as hex; refused unless it is SHA-256 of the round's signature."""
    b = fetch(BEACON + str(r))
    if b.get("round") != r or hashlib.sha256(bytes.fromhex(b["signature"])).hexdigest() != b["randomness"]:
        raise ValueError("beacon round %d: the randomness is not the hash of its signature" % r)
    return b["randomness"]


class Chain:
    """The NIKA timechain: a file of one sealed record per line, in the form of the reference program's run (the sealed
    fields, the accepted moves, prev and hash), and a file of the set of every window, {key: unicorns}. Opening
    verifies both whole by the reference verify and replays the balances."""

    def __init__(self, path, sets_path):
        self.path, self.sets_path = path, sets_path
        self.records, self.sets = self._read(path), self._read(sets_path)
        if len(self.records) != len(self.sets):
            raise ValueError("the chain does not verify: %d records, %d sets" % (len(self.records), len(self.sets)))
        why = P["verify"](FIRST, self._tuples(self.records), self.sets)
        if why:
            raise ValueError("the chain does not verify: " + why)
        self.carry, self.prev, self.bal, self.sent, self.opening = 0, P["ZERO"], {}, {}, {}
        for r, members in zip(self.records, self.sets):
            self._apply(r["n"], members, r["seed"], [tuple(m) for m in r["moves"]])

    @staticmethod
    def _read(path):
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    @staticmethod
    def _tuples(records):
        """Records as the reference program holds them: moves as tuples (JSON gives lists)."""
        return [dict(r, moves=[tuple(m) for m in r["moves"]]) for r in records]

    def _apply(self, n, members, seed, offered):
        self.opening[n] = {m: self.bal.get(m, 0) for m in members}
        self.opening.pop(n - KEEP, None)
        body, ok = P["step"](n, self.carry, members, seed, offered, self.bal, self.sent, FIRST)
        body["moves"] = ok
        body["prev"], body["hash"] = self.prev, P["seal"](body, self.prev)
        self.carry, self.prev = body["carry_out"], body["hash"]
        return body

    @property
    def head(self):
        """The number of the last sealed window."""
        return len(self.records)

    def seal(self, members, seed, offered=()):
        """Seal the next window: its set {key: unicorns}, the draw among its leaders on the balances at its opening, the
        prize, then its transfers in the order of arrival. A move is (sender, recipient, amount, sent total after it),
        amounts in units."""
        n = self.head + 1
        if n >= FIRST[-1]:
            raise ValueError("window %d: after the last period" % n)
        members = {k: int(members[k]) for k in sorted(members)}
        if any(c not in range(TAPS * W + 1) for c in members.values()):
            raise ValueError("window %d: a count above the cap" % n)
        body = self._apply(n, members, seed, [tuple(m) for m in offered])
        body["moves"] = [list(m) for m in body["moves"]]
        for path, item in ((self.sets_path, members), (self.path, body)):
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(item, sort_keys=True, separators=(",", ":")) + "\n")
                f.flush()
                os.fsync(f.fileno())
        self.records.append(body)
        self.sets.append(members)
        return body

    def balance(self, key):
        return self.bal.get(key, 0)

    def weight(self, key):
        return P["weight"](self.balance(key))

    def opened(self, n):
        """The balances of window n's members at its opening, on which it was drawn: kept for the last KEEP windows
        (None before them); anyone re-derives them from the whole chain with verify.py."""
        return self.opening.get(n)

    def commitment(self, n, members):
        """The commitment of window n, published at its close and before its beacon round."""
        return {"n": n, "set_root": P["set_root"](members), "round": beacon_round(n)}


# ---- the signed statements, as bytes (owned here until section 5.1 of the specification takes them) ----
# Every statement starts with its own tag, so a signature of one kind is never a signature of another.

def beat_statement(n, count):
    """What a presence key signs to be present in window n with its count of unicorns so far."""
    return b"NIKA/beat/2" + n.to_bytes(8, "big") + count.to_bytes(8, "big")


def receipt_statement(n, key, count):
    """What the operator signs for an accepted heartbeat of the key (hex) in window n with its count."""
    return b"NIKA/receipt/2" + n.to_bytes(8, "big") + bytes.fromhex(key) + count.to_bytes(8, "big")


def commit_statement(n, set_root):
    """What the operator signs at the close of window n, before its beacon round."""
    return b"NIKA/commit/1" + n.to_bytes(8, "big") + bytes.fromhex(set_root)


def record_statement(h):
    """What the operator signs for a sealed record: its hash."""
    return b"NIKA/record/1" + bytes.fromhex(h)


def move_statement(to, amount, sent):
    """What a sender's key signs to move amount units to the key to, its sent total becoming sent."""
    return b"NIKA/move/1" + bytes.fromhex(to) + amount.to_bytes(8, "big") + sent.to_bytes(8, "big")


def is_key(k):
    """A presence key: 64 lowercase hex signs, the Ed25519 public key."""
    return isinstance(k, str) and len(k) == 64 and all(c in "0123456789abcdef" for c in k)
