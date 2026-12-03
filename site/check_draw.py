#!/usr/bin/env python3
"""Check of the site's draw (site/draw.js) against the reference program of the specification.

The specification owns the draw (Appendix B, function draw); this check reads the program from the text, runs the
same draws in node through draw.js and compares every winner: vectors V4 and V5 and 2 000 random windows.
Exit code 0: the site draws as the specification does.
"""
import hashlib, json, os, random, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from spec import reference  # noqa: E402  the reference program has one reader: spec.py

HERE = os.path.dirname(os.path.abspath(__file__))


def cases(U):
    h = lambda s: hashlib.sha256(s).hexdigest()
    out = [(h(b"NIKA"), 1, {"c": 0, "a": 0, "b": 0}), (h(b"NIKA"), 1, {"c": 0, "a": U, "b": 0})]
    out += [(h(b"%d" % i), 1, {"a": 0, "b": 5 * U}) for i in range(0, 70000, 35)]
    rnd = random.Random(7)
    for i in range(2000):
        ids = rnd.sample(["p%d" % j for j in range(40)] + ["Ника", "z", "A"], rnd.randint(1, 9))
        bal = {k: rnd.choice([0, 1, U - 1, U, 3 * U + 7, 60 * U, 10**6 * U]) for k in ids}
        out.append((h(b"r%d" % i), rnd.randint(1, 6311520), bal))
    return out


NODE = r"""
const { nikaDraw } = require(process.argv[1]);
const data = JSON.parse(require("fs").readFileSync(0, "utf8"));
(async function () {
  const U = BigInt(data.U), out = [];
  for (const [seed, n, bal] of data.cases) {
    const m = new Map(Object.entries(bal).map(function (e) { return [e[0], BigInt(e[1])]; }));
    out.push((await nikaDraw(seed, n, m, U)).winner);
  }
  process.stdout.write(JSON.stringify(out));
})();
"""


def main():
    ns = reference()
    U = ns["U"]
    cs = cases(U)
    want = [ns["draw"](s, n, list(b), b) for s, n, b in cs]
    r = subprocess.run(["node", "-e", NODE, os.path.join(HERE, "draw.js")],
                       input=json.dumps({"U": str(U), "cases": [[s, n, {k: str(v) for k, v in b.items()}] for s, n, b in cs]}),
                       capture_output=True, text=True)
    if r.returncode:
        print("FAIL node:", r.stderr[-500:])
        return 1
    got = json.loads(r.stdout)
    bad = [i for i, (x, y) in enumerate(zip(want, got)) if x != y]
    print("V4: %s / %s" % (got[0], got[1]))
    print("%d draws, %d differ" % (len(want), len(bad)))
    return 1 if bad or len(got) != len(want) else 0


if __name__ == "__main__":
    sys.exit(main())
