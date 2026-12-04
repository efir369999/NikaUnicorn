#!/usr/bin/env python3
"""Check of the NIKA specification against its own reference program.

The specification owns the program (Appendix B), the vectors (Appendix A)
and the numbers of sections 3, 4 and 12; this check reads them from the
text, runs the program and confirms every number. Exit code 0: all hold.
"""
import collections, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec  # noqa: E402  the one reader of the specification
COL = re.compile(r"\s{2,}")


def num(s):
    return int(s.replace(" ", ""))


def fmt(x):
    return "{:,}".format(x).replace(",", " ")


def nika(x, U):
    whole, frac = divmod(x, U)
    return fmt(whole) + ("." + "%09d" % frac if frac else "")


def table(lines, header):
    a = lines.index(header) + 1
    rows = []
    while lines[a].strip():
        rows.append(COL.split(lines[a].strip()))
        a += 1
    return rows


def main():
    text = spec.text()
    lines = text.split("\n")
    t = re.sub(r"\s+", " ", text)
    fails = []

    def check(name, ok):
        print(("ok   " if ok else "FAIL ") + name)
        if not ok:
            fails.append(name)

    ns = spec.reference()
    U, S, R, W, h = (ns[k] for k in "U S R W h".split())
    periods, reward, draw, run, verify = (
        ns[k] for k in "periods reward draw run verify".split())
    f = periods(2027, 1)

    check("S = 31 536 000 NIKA, R = 60 NIKA, W = 60 s",
          S == 31536000 * U and R == 60 * U and W == 60
          and "31 536 000 000 000 000 u" in t and "60 000 000 000 u" in t)
    check("S above 2^53, below 2^64",
          max(S, 2**53) == S and max(S, 2**64) == 2**64)
    check("36 periods with a reward: R / 2^35 = 1 u, R / 2^36 = 0",
          R // 2**35 == 1 and R // 2**36 == 0 and len(f) == 37
          and "Periods with a reward 36" in t)
    weight = ns["weight"]
    check("weight 1 + isqrt(u): 1 unicorn 2, 3 unicorns 2, 4 unicorns 3, "
          "the cap 28",
          [weight(c) for c in (1, 3, 4, 780)] == [2, 2, 3, 28]
          and "w(u) 1 + ⌊√u⌋, u its unicorns in the window" in t
          and "1 + ⌊√780⌋ = 28" in t)

    check("V1 periods 1, 2, 3 and 36",
          "are %s, %s and %s" % (fmt(f[1]), fmt(f[2]), fmt(f[3])) in t
          and "period 36, the first without a reward, is %s" % fmt(f[36])
          in t)
    a30, a3 = 2 * 4 * 30 * 1440 + 1, 365 * 1440 // 3 + 1
    check("V1 refuses 4 x 30 days and a third of a year",
          "period 2 at window %s" % fmt(a30) in t and a30 != f[2]
          and "period 1 at window %s" % fmt(a3) in t and a3 != f[1])
    for n, k, r in table(lines, "    Window          k   Reward r_n"):
        check("V2 window %s" % n, reward(num(n), f) == num(r)
              and (num(k) == 36 or R // 2**num(k) == num(r)))
    check("V2 rounding to nearest pays 2 u in period 35",
          round(R / 2**35) == 2 and "pays 2 u in period 35" in t)
    head = "    Period k  Months from G   Reward per window (u)"
    for k, months, r in table(lines, head):
        kk = num(k)
        check("section 4 period %d" % kk, R // 2**kk == num(r)
              and str(4 * kk) in months.split()[:2])

    spans = [f[k + 1] - f[k] for k in range(36)]
    check("section 4 a period holds 172 800 to 177 120 windows",
          "%s to %s windows" % (fmt(min(spans)), fmt(max(spans))) in t)
    check("Proposition 4: at most 2 x 60 x 177 120 = 21 254 400",
          "2 × 60 × 177 120 = %s NIKA" % fmt(2 * 60 * 177120) in t
          and sum(R // 2**k for k in range(36)) * 177120 // U
          == 2 * 60 * 177120 - 1)

    def tot(f, last=36):
        return sum((f[k + 1] - f[k]) * (R // 2**k) for k in range(last))

    g = [periods(y, m) for y in range(2027, 2031) for m in range(1, 13)]
    T = sorted(tot(x) for x in g)
    Y = sorted(tot(x, 3) for x in g)
    check("section 4 first year %s to %s NIKA" % (nika(Y[0], U),
                                                  nika(Y[-1], U)),
          "releases %s to %s NIKA" % (nika(Y[0], U), nika(Y[-1], U)) in t)
    check("section 4 schedule %s to %s NIKA" % (nika(T[0], U),
                                                nika(T[-1], U)),
          "releases %s to %s NIKA" % (nika(T[0], U), nika(T[-1], U)) in t)
    check("section 4 never released %s to %s NIKA" % (
        nika(S - T[-1], U), nika(S - T[0], U)),
          "remaining %s to %s NIKA" % (nika(S - T[-1], U),
                                       nika(S - T[0], U)) in t)
    check("abstract and 15.3 rounded ranges",
          "between %.1f and %.1f million NIKA" % (
              T[0] / U / 1e6, T[-1] / U / 1e6) in t
          and "between %.2f and %.2f million" % (
              (S - T[-1]) / U / 1e6, (S - T[0]) / U / 1e6) in t)
    check("section 4 genesis 1 January 2027",
          f[3] - 1 == 525600 and "exactly %s windows and releases %s NIKA"
          % (fmt(f[3] - 1), nika(tot(f, 3), U)) in t
          and "whole schedule releases %s NIKA" % nika(tot(f), U) in t)

    chain, bal = run(f, [{}, {"a": 0}, {"a": 0, "b": 1}], ["00" * 32] * 3)
    check("V3 empty windows release nothing, the next pays only its own %s"
          % fmt(R),
          [r["winner"] for r in chain] == ["", "", "b"]
          and [r["released"] for r in chain] == [0, 0, R] and bal == {"b": R}
          and "«b» wins r_3 = %s" % fmt(R) in t
          and "A_3 = %s" % fmt(R) in t
          and "pays «b»\n%s" % fmt(3 * R) in text)

    seed = h(b"NIKA").hex()
    x = int.from_bytes(h(bytes.fromhex(seed) + (1).to_bytes(8, "big")),
                       "big")
    ids = ["c", "a", "b"]
    w0 = draw(seed, 1, {k: 1 for k in ids})
    w1 = draw(seed, 1, {"c": 1, "a": 4, "b": 1})
    unsorted = ids[x % (2 * len(ids)) // 2]
    check("V4 draw %s, with a = 4 unicorns %s" % (w0, w1),
          seed in t and "the winner is «%s» when each has 1 unicorn and «%s»"
          " when «a» has 4" % (w0, w1) in t and w0 != w1
          and "unsorted identifiers, which picks «%s»" % unsorted in t
          and unsorted != w0
          and "picks «%s» in both cases" % w0 in t)

    cnt = collections.Counter(draw(h(b"%d" % i).hex(), 1,
                                   {"a": 1, "b": 13 * W})
                              for i in range(70000))
    check("V5 a %d, b %d" % (cnt["a"], cnt["b"]),
          "«a» wins %s times and «b» %s times" % (fmt(cnt["a"]),
                                                   fmt(cnt["b"])) in t
          and abs(cnt["b"] / cnt["a"] - 14) * 10 // 14 == 0)

    tx = [("a", "b", 10, 10), ("a", "c", 55, 65), ("a", "c", 5, 5),
          ("b", "a", 0, 0), ("a", "c", 5, 15)]
    tx = [(s, d, a * U, x * U) for s, d, a, x in tx]
    chain, bal = run(f, [{"a": 1}, {"b": 1}], [seed] * 2, [[], tx])
    check("V6 transfers: first and last accepted, a 45, b 70, c 5",
          chain[1]["moves"] == [tx[0], tx[4]]
          and bal == {"a": 45 * U, "b": 70 * U, "c": 5 * U}
          and sum(bal.values()) == chain[1]["released"] == 2 * R
          and "a 45, b 70 and c 5 NIKA" in t)

    fl, it = 0.0, 0
    for k in range(36):
        r = R // 2**k
        for _ in range(f[k + 1] - f[k]):
            fl += float(r)
            it += r
    check("V7 A = %s, first year %s, never %s" % (
        fmt(it), fmt(tot(f, 3)), fmt(S - it)),
          it == tot(f) and "A = %s, of which the first year releases %s"
          % (fmt(it), fmt(tot(f, 3))) in t
          and "S − A = %s" % fmt(S - it) in t)
    check("V7 double accumulator ends %s u over" % fmt(int(fl) - it),
          int(fl) - it in range(1, 10**9)
          and "ends %s u over" % fmt(int(fl) - it) in t)

    root = ns["set_root"]({"c": 0, "a": 0, "b": 0})
    check("V8 set root " + root[:16], root in t
          and ns["set_root"]({"a": 0, "b": 0, "c": 1}) != root)

    game = {"a": 13 * W, "b": 25, "c": 9}
    w0 = run(f, [game], [seed])[0][0]["winner"]
    top = max(game, key=game.get)
    linear, xl = None, x % sum(game.values())
    for k in sorted(game):
        xl -= game[k]
        if linear is None and xl in range(-game[k], 0):
            linear = k
    check("V9 the game: weights 28 6 4, winner %s, the most %s, linear %s"
          % (w0, top, linear),
          [weight(game[k]) for k in "abc"] == [28, 6, 4]
          and "the weights are 28, 6 and 4 and the\nwinner is «%s»" % w0
          in text and w0 != top and w0 != linear
          and "gives it to «%s»" % top in t
          and "count, which picks «%s»" % linear in t
          and ns["TAPS"] == 13 and "T W = %d" % (13 * W) in t
          and "Unicorns a second T 13" in t)

    M, Y1 = 1000000, 525600
    check("section 12 cost of publication",
          all(s in t for s in (
              "%s bytes a window and %s bytes" % (fmt(32 * M),
                                                  fmt(32 * M * Y1)),
              "%s bytes a window and %s bytes" % (fmt(M // 8),
                                                  fmt(M // 8 * Y1)),
              "about %s signatures" % fmt(-(-M // W))))
          and "%.1f terabytes" % (32 * M * Y1 / 1e12) in t
          and "%.1f gigabytes" % (M // 8 * Y1 / 1e9) in t)

    random.seed(1)
    sets = [{"p%d" % i: random.choice([0, 3, 780]) for i in random.sample(
        range(50), random.choice([0, 1, 3, 7, 13, 49]))} for _ in range(300)]
    seeds = [h(b"s%d" % i).hex() for i in range(300)]
    chain, bal = run(f, sets, seeds)
    check("verify accepts an honest chain", verify(f, chain, sets) == "")
    c = [dict(r) for r in chain]
    c[100]["winner"] = "p0" if c[100]["winner"] != "p0" else "p1"
    check("verify refuses a changed winner", verify(f, c, sets) != "")
    c = [dict(r) for r in chain]
    c[100]["seed"] = seeds[101]
    check("verify refuses a changed seed", verify(f, c, sets) != "")
    s2 = [dict(s) for s in sets]
    s2[5]["intruder"] = 0
    check("verify refuses a changed set", verify(f, chain, s2) != "")
    i = next(k for k, s in enumerate(sets) if s)
    s2 = [dict(s) for s in sets]
    s2[i] = {k: v + 1 for k, v in s2[i].items()}
    check("verify refuses a changed count", verify(f, chain, s2) != "")
    s2 = [dict(s) for s in sets]
    s2[i] = {k: 13 * W + 1 for k in s2[i]}
    check("verify refuses a count above the cap",
          "above the cap" in verify(f, chain, s2))
    winners = [r["winner"] for r in chain]
    w = next(s for s in winners if s)
    i = winners.index(w)
    c = [dict(r) for r in chain]
    c[i]["moves"] = [(w, "z", 10**6 * R, 10**6 * R)]
    check("verify refuses a transfer above the balance",
          "refused" in verify(f, c, sets))
    offered = [[] for _ in sets]
    offered[i + 1] = [(w, "z", U, U)]
    chain, bal = run(f, sets, seeds, offered)
    check("verify accepts an honest transfer",
          verify(f, chain, sets) == "" and bal.get("z") == U)
    c = [dict(r) for r in chain]
    c[i + 1]["moves"] = [(w, "y", U, U)]
    check("verify refuses a redirected transfer", verify(f, c, sets) != "")
    short = [1, 3]
    chain, bal = run(short, [{"a": 0}] * 3, [seed] * 3)
    check("verify refuses a window after the last period",
          "after the last period" in verify(short, chain, [{"a": 0}] * 3))

    print("\n%d failed" % len(fails) if fails else "\nall hold")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
