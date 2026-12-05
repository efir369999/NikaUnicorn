#!/usr/bin/env python3
"""The window engine of NIKA: the calendar of windows, the beacon of every draw and the sealing of the timechain
(specification sections 4 to 6). Every rule is the specification's: the release, the draw, the transfers and the seal
are the functions of its reference program (Appendix B), read through spec.py and called here, never repeated.

What this module adds is only what the reference program takes as given:
- the window of a moment and the moment of a window, from the genesis G of the parameter table;
- the beacon round of a window: the first drand quicknet round whose time is at least the close plus the delay;
- the beacon value of a round, fetched from drand and checked to be SHA-256 of the round's signature;
- the cap of the game: a count received t seconds after a window opens is at most TAPS (floor t + 1) (section 7);
- the chain itself: an append-only file of sealed records, one of the sets and one of the signatures of the accepted
  transfers, verified whole on opening, and the entitlement root of every settlement epoch (section 8).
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
BEACON = "https://api.drand.sh/%s/public/" % DRAND["chain"]
# the settlement epoch is open in section 3 (15.3, item 4): the testnet settles every hour of windows; the main value
# enters the table when it is fixed
EPOCH = 60
ZERO_SIG = "00" * 64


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
    fields, the accepted moves, prev and hash), a file of the set of every window, {key: unicorns}, and a file of the
    accepted transfers with their two signatures, the move and the sender's new sent total (moves_path; none in the
    reference program's own checks). Opening verifies the records and sets whole by the reference verify and replays
    the balances; no balance enters a draw. At the close of every epoch's last window the entitlement root is made
    (settle): roots holds every one, tree the last with its leaves and levels."""

    def __init__(self, path, sets_path, moves_path=None):
        self.path, self.sets_path, self.moves_path = path, sets_path, moves_path
        self.records, self.sets = self._read(path), self._read(sets_path)
        if len(self.records) != len(self.sets):
            raise ValueError("the chain does not verify: %d records, %d sets" % (len(self.records), len(self.sets)))
        why = P["verify"](FIRST, self._tuples(self.records), self.sets)
        if why:
            raise ValueError("the chain does not verify: " + why)
        self.prev, self.bal, self.sent, self.sigs, self.roots, self.tree = P["ZERO"], {}, {}, {}, [], None
        signed = {(m["move"][0], m["move"][3]): (m["sig"], m["sentsig"])
                  for m in (self._read(moves_path) if moves_path else [])}
        for r, members in zip(self.records, self.sets):
            self._apply(r["n"], members, r["seed"], [tuple(m) for m in r["moves"]], signed)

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

    def _apply(self, n, members, seed, offered, signed):
        body, ok = P["step"](n, members, seed, offered, self.bal, self.sent, FIRST)
        body["moves"] = ok
        body["prev"], body["hash"] = self.prev, P["seal"](body, self.prev)
        self.prev = body["hash"]
        for m in ok:
            if signed.get((m[0], m[3]), ("", ""))[1]:
                self.sigs[(m[0], m[3])] = signed[(m[0], m[3])][1]
        if not n % EPOCH:
            self.tree = settle(n, self.bal, self.sent, self.sigs, body["hash"])
            self.roots.append(self.tree[0])
        return body

    @property
    def head(self):
        """The number of the last sealed window."""
        return len(self.records)

    def seal(self, members, seed, offered=(), signed=None):
        """Seal the next window: its set {key: unicorns}, the draw among its players weighted by their unicorns of the
        window, its own reward to the winner or nothing, then its transfers in the order of arrival. A move is
        (sender, recipient, amount, sent total after it), amounts in units; signed[(sender, sent total)] holds its two
        signatures (move, sent), written with every accepted move to moves_path before the record."""
        signed = signed or {}
        n = self.head + 1
        if n >= FIRST[-1]:
            raise ValueError("window %d: after the last period" % n)
        members = {k: int(members[k]) for k in sorted(members)}
        if any(c not in range(TAPS * W + 1) for c in members.values()):
            raise ValueError("window %d: a count above the cap" % n)
        body = self._apply(n, members, seed, [tuple(m) for m in offered], signed)
        body["moves"] = [list(m) for m in body["moves"]]
        moved = [{"n": n, "move": m, "sig": signed.get((m[0], m[3]), ("", ""))[0],
                  "sentsig": signed.get((m[0], m[3]), ("", ""))[1]} for m in body["moves"]]
        items = [(self.moves_path, m) for m in moved if self.moves_path] + [(self.sets_path, members), (self.path, body)]
        for path, item in items:
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(item, sort_keys=True, separators=(",", ":")) + "\n")
                f.flush()
                os.fsync(f.fileno())
        self.records.append(body)
        self.sets.append(members)
        return body

    def balance(self, key):
        return self.bal.get(key, 0)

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


def sent_statement(g, sent):
    """What a key signs with every transfer, besides its move: its new sent total on the network of genesis g. The
    entitlement tree carries the last of these signatures, and the minter checks it under challenge (section 8)."""
    return b"NIKA/sent/1" + g.to_bytes(8, "big") + sent.to_bytes(8, "big")


def claim_statement(minter, pay_to, entitled):
    """What a key signs to claim on TON: the minter and the basechain address paid (the hashes of both, hex) and the
    entitlement claimed, received - sent of its leaf. A claim signed for one leaf pays nothing under another."""
    return b"NIKA/claim/1" + bytes.fromhex(minter) + bytes.fromhex(pay_to) + entitled.to_bytes(8, "big")


# ---- the entitlement tree (section 8): a Merkle sum tree over the leaves (key, received, sent, sig), sorted by key ----
# A leaf hashes as SHA-256(0x00, key, received, sent, sig) and sums received - sent; an inner node hashes as
# SHA-256(0x01, left hash, left sum, right hash, right sum) and sums both; an odd node is promoted unpaired. Sums are
# 8 bytes, the signature 64 (zero bytes while sent is 0). The minter on TON recomputes the same.

def ent_leaf(key, received, sent, sig):
    if received < sent:
        raise ValueError("a leaf sends more than it received")
    data = b"\x00" + bytes.fromhex(key) + received.to_bytes(8, "big") + sent.to_bytes(8, "big") + bytes.fromhex(sig)
    return hashlib.sha256(data).digest(), received - sent


def ent_node(left, right):
    data = b"\x01" + left[0] + left[1].to_bytes(8, "big") + right[0] + right[1].to_bytes(8, "big")
    return hashlib.sha256(data).digest(), left[1] + right[1]


def ent_tree(leaves):
    """The levels of the tree over leaves [(key, received, sent, sig)], sorted by key; the top is levels[-1][0]."""
    leaves = sorted(leaves)
    if [k for k, *_ in leaves] != sorted({k for k, *_ in leaves}):
        raise ValueError("a key twice in the tree")
    levels = [[ent_leaf(*x) for x in leaves]]
    while len(levels[-1]) - 1 in range(1, len(levels[-1])):
        lv = levels[-1]
        levels.append([ent_node(lv[i], lv[i + 1]) if i + 1 in range(len(lv)) else lv[i] for i in range(0, len(lv), 2)])
    return levels


def ent_path(levels, i):
    """The siblings of leaf i from the leaf up, as (hash, sum); a promoted level has none."""
    path = []
    for lv in levels[:-1]:
        j = i ^ 1
        if j in range(len(lv)):
            path.append(lv[j])
        i //= 2
    return path


def ent_proof(levels, leaves, j):
    """The proof of leaf j, as a claim and a challenge carry it: the leaf, its index and its path from the leaf up."""
    k, received, sent, sig = leaves[j]
    return {"key": k, "received": received, "sent": sent, "sig": sig, "index": j,
            "path": [[h.hex(), s] for h, s in ent_path(levels, j)]}


def settle(n, bal, sent, sigs, head):
    """The entitlement root at the close of window n (section 8, item 3), as the minter's Anchor carries it: top, total,
    window, leaves and head. One leaf (key, received, sent, sig) for every key that has received, received being its
    balance plus its sent total and sig its signature of that sent total (sigs[(key, sent)]), zero while sent is 0.
    The total T is what the windows to n released, by conservation. Returns the root, the leaves and the levels."""
    keys = sorted(set(bal).union(sent))
    leaves = [(k, bal.get(k, 0) + sent.get(k, 0), sent.get(k, 0), sigs.get((k, sent.get(k, 0)), ZERO_SIG))
              for k in keys if bal.get(k, 0) + sent.get(k, 0)]
    levels = ent_tree(leaves) if leaves else [[(bytes(32), 0)]]
    top, total = levels[-1][0]
    return {"n": n, "top": top.hex(), "total": total, "leaves": len(leaves), "head": head}, leaves, levels


def is_key(k):
    """A presence key: 64 lowercase hex signs, the Ed25519 public key."""
    return isinstance(k, str) and len(k) == 64 and all(c in "0123456789abcdef" for c in k)
