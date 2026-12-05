#!/usr/bin/env python3
"""Check of the window engine's core against the specification's reference program.
Run: python3 -B engine/check_core.py [--live]   (--live also fetches a real drand round). Exit code 0: all hold."""
import hashlib, json, os, random, sys, tempfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core  # noqa: E402

fails = []


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        fails.append(name)


P, G, W, F = core.P, core.G, core.W, core.FIRST
check("G is 00:00 UTC 1 January 2027", G == int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp()))
check("before G no window, G opens window 1, G + 60 opens window 2",
      core.window_at(G - 1) == 0 and core.window_at(G) == 1 and core.window_at(G + W - 1) == 1
      and core.window_at(G + W) == 2)
check("window 525 601 opens period 2 exactly a year after G",
      core.bounds(F[3])[0] == int(datetime(2028, 1, 1, tzinfo=timezone.utc).timestamp()))
ok = True
for n in (1, 2, 3, 1000, 172801, F[-1] - 1):
    r, t = core.beacon_round(n), core.bounds(n)[1] + core.DELTA
    ok = ok and core.round_time(r) - t in range(core.DRAND["period"]) and core.round_time(r - 1) - t in range(-3, 0)
check("the beacon round is the first at or after close + delay", ok)
o = core.bounds(5)[0]
check("the cap: 13 in the first second, 26 at 1.0 s, 780 at the close and after",
      core.cap(5, o) == 13 and core.cap(5, o + 0.99) == 13 and core.cap(5, o + 1) == 26 and core.cap(5, o + 59.9) == 780
      and core.cap(5, o + 600) == 780)
check("the statements of a heartbeat and its receipt carry the count",
      core.beat_statement(1, 7) != core.beat_statement(1, 8)
      and core.receipt_statement(1, "ab" * 32, 7) != core.receipt_statement(1, "ab" * 32, 8))

sig = hashlib.sha256(b"sig").hexdigest()
good = {"round": 7, "signature": sig, "randomness": hashlib.sha256(bytes.fromhex(sig)).hexdigest()}
check("a beacon whose randomness is the hash of its signature is taken",
      core.beacon(7, lambda u: good) == good["randomness"])
for bad in (dict(good, randomness="00" * 32), dict(good, round=8)):
    try:
        core.beacon(7, lambda u: bad)
        check("a forged beacon is refused", False)
    except ValueError:
        check("a forged beacon is refused", True)

d = tempfile.mkdtemp(prefix="nika-core-")
cp, sp, mp = os.path.join(d, "chain.jsonl"), os.path.join(d, "sets.jsonl"), os.path.join(d, "moves.jsonl")
K = [hashlib.sha256(b"k%d" % i).hexdigest() for i in range(30)]   # keys as the tree holds them: 64 hex signs
Z, Y = hashlib.sha256(b"z").hexdigest(), hashlib.sha256(b"y").hexdigest()
random.seed(7)
sets = [{K[i]: random.choice([0, 3, 3, 780, random.randrange(781)])
         for i in random.sample(range(30), random.choice([0, 1, 2, 5, 29]))} for _ in range(200)]
seeds = [hashlib.sha256(b"s%d" % i).hexdigest() for i in range(200)]
U = P["U"]
offered = [[] for _ in sets]
ref, bal = P["run"](F, sets, seeds)
first = next(i for i, r in enumerate(ref) if r["winner"])
w = ref[first]["winner"]
offered[first + 1] = [(w, Z, U, U), (w, Y, 10**9 * U, 10**9 * U + U), (w, Z, U, 2 * U)]
signed = {(m[0], m[3]): ("%0128x" % m[3], "%0128x" % (m[3] + 7)) for m in offered[first + 1]}
ref, bal = P["run"](F, sets, seeds, offered)
c = core.Chain(cp, sp, mp)
for m, s, o in zip(sets, seeds, offered):
    c.seal(m, s, o, signed)
check("the engine seals what the reference program runs",
      [r["hash"] for r in c.records] == [r["hash"] for r in ref] and c.bal == bal and c.balance(Z) == 2 * U)
ok, beaten = True, 0
for r, m in zip(ref, sets):
    players = [k for k in m if m[k]]
    ok = ok and (r["winner"] in players if players else r["winner"] == "")
    beaten += bool(players) and m.get(r["winner"], 0) != max(m.values())
check("every winner has a unicorn in its window, a window without one has no winner", ok)
check("the draw is weighted, not the most unicorns: %d windows won below the top count" % beaten, beaten)
try:
    core.Chain(os.path.join(d, "x.jsonl"), os.path.join(d, "y.jsonl")).seal({K[1]: 781}, seeds[0])
    check("a count above 780 is refused at the seal", False)
except ValueError:
    check("a count above 780 is refused at the seal", True)
again = core.Chain(cp, sp, mp)
check("the chain reopens verified, with the same head and balances",
      again.head == 200 and again.prev == ref[-1]["hash"] and again.bal == bal)

# the settlement (section 8): a root at the close of every epoch, its total what the windows released
check("an entitlement root at windows 60, 120 and 180, each total what the chain released to it",
      [x["n"] for x in c.roots] == [60, 120, 180]
      and all(x["total"] == ref[x["n"] - 1]["released"] and x["head"] == ref[x["n"] - 1]["hash"] for x in c.roots))
moved = [json.loads(x) for x in open(mp)]
check("the accepted transfers are published with their two signatures, the refused one is not",
      [m["move"] for m in moved] == [list(offered[first + 1][0]), list(offered[first + 1][2])]
      and all((m["sig"], m["sentsig"]) == signed[(m["move"][0], m["move"][3])] for m in moved))
check("the roots reopen the same from the files", again.roots == c.roots)
root, leaves, levels = c.tree
mine = dict((k, (r_, s_, g_)) for k, r_, s_, g_ in leaves)
check("the sender's leaf: received its prizes, sent 2 NIKA, its signature of that sent total; the recipient's sent 0",
      mine[w][1] == 2 * U and mine[w][0] == bal[w] + 2 * U and mine[w][2] == signed[(w, 2 * U)][1]
      and mine[Z] == (2 * U, 0, core.ZERO_SIG))


def fold(p, size):
    """The top a claim reaches from its proof, as the minter folds it: by the index and the number of leaves."""
    h, j, path = core.ent_leaf(p["key"], p["received"], p["sent"], p["sig"]), p["index"], list(p["path"])
    while size - 1:
        if j ^ 1 in range(size):
            s = path.pop(0)
            s = (bytes.fromhex(s[0]), s[1])
            h = core.ent_node(h, s) if j % 2 == 0 else core.ent_node(s, h)
        j, size = j // 2, (size + 1) // 2
    return h


check("every leaf's proof folds to the root of %d leaves" % len(leaves),
      all(fold(core.ent_proof(levels, leaves, j), len(leaves)) == (bytes.fromhex(root["top"]), root["total"])
          for j in range(len(leaves))))
lines = open(cp).read().split("\n")
r = json.loads(lines[first])
r["winner"] = K[0] if r["winner"] != K[0] else K[1]
lines[first] = json.dumps(r, sort_keys=True, separators=(",", ":"))
open(cp, "w").write("\n".join(lines))
try:
    core.Chain(cp, sp)
    check("a changed winner in the file is refused on opening", False)
except ValueError as e:
    check("a changed winner in the file is refused on opening (%s)" % e, True)

if "--live" in sys.argv:
    import time
    r = core.window_at(int(time.time()))
    rnd = (int(time.time()) - core.DRAND["genesis"]) // core.DRAND["period"] - 5
    check("a live quicknet round %d verifies" % rnd, len(core.beacon(rnd)) == 64)

print("\n%d failed" % len(fails) if fails else "\nall hold")
sys.exit(1 if fails else 0)
