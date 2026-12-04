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
cp, sp = os.path.join(d, "chain.jsonl"), os.path.join(d, "sets.jsonl")
random.seed(7)
sets = [{"k%d" % i: random.choice([0, 3, 3, 780, random.randrange(781)])
         for i in random.sample(range(30), random.choice([0, 1, 2, 5, 29]))} for _ in range(200)]
seeds = [hashlib.sha256(b"s%d" % i).hexdigest() for i in range(200)]
U = P["U"]
offered = [[] for _ in sets]
ref, bal = P["run"](F, sets, seeds)
first = next(i for i, r in enumerate(ref) if r["winner"])
w = ref[first]["winner"]
offered[first + 1] = [(w, "z", U, U), (w, "y", 10**9 * U, 10**9 * U + U), (w, "z", U, 2 * U)]
ref, bal = P["run"](F, sets, seeds, offered)
c = core.Chain(cp, sp)
for m, s, o in zip(sets, seeds, offered):
    c.seal(m, s, o)
check("the engine seals what the reference program runs",
      [r["hash"] for r in c.records] == [r["hash"] for r in ref] and c.bal == bal and c.balance("z") == 2 * U)
ok, beaten = True, 0
for r, m in zip(ref, sets):
    players = [k for k in m if m[k]]
    ok = ok and (r["winner"] in players if players else r["winner"] == "")
    beaten += bool(players) and m.get(r["winner"], 0) != max(m.values())
check("every winner has a unicorn in its window, a window without one has no winner", ok)
check("the draw is weighted, not the most unicorns: %d windows won below the top count" % beaten, beaten)
try:
    core.Chain(os.path.join(d, "x.jsonl"), os.path.join(d, "y.jsonl")).seal({"k1": 781}, seeds[0])
    check("a count above 780 is refused at the seal", False)
except ValueError:
    check("a count above 780 is refused at the seal", True)
again = core.Chain(cp, sp)
check("the chain reopens verified, with the same head and balances",
      again.head == 200 and again.prev == ref[-1]["hash"] and again.bal == bal)
lines = open(cp).read().split("\n")
r = json.loads(lines[first])
r["winner"] = "k0" if r["winner"] != "k0" else "k1"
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
