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


def cases():
    h = lambda s: hashlib.sha256(s).hexdigest()
    out = [(h(b"NIKA"), 1, {"c": 1, "a": 1, "b": 1}), (h(b"NIKA"), 1, {"c": 1, "a": 4, "b": 1})]
    out += [(h(b"%d" % i), 1, {"a": 1, "b": 780}) for i in range(0, 70000, 35)]
    rnd = random.Random(7)
    for i in range(2000):
        ids = rnd.sample(["p%d" % j for j in range(40)] + ["Ника", "z", "A"], rnd.randint(1, 9))
        counts = {k: rnd.choice([0, 0, 1, 2, 3, 4, 8, 9, 15, 16, 24, 25, 779, 780]) for k in ids}
        out.append((h(b"r%d" % i), rnd.randint(1, 6311520), counts))
    return out


NODE = r"""
const { nikaDraw } = require(process.argv[1]);
const data = JSON.parse(require("fs").readFileSync(0, "utf8"));
(async function () {
  const out = [];
  for (const [seed, n, counts] of data.cases) {
    out.push((await nikaDraw(seed, n, new Map(Object.entries(counts)))).winner);
  }
  process.stdout.write(JSON.stringify(out));
})();
"""


def main():
    ns = reference()
    cs = cases()
    want = [ns["draw"](s, n, c) for s, n, c in cs]
    r = subprocess.run(["node", "-e", NODE, os.path.join(HERE, "draw.js")],
                       input=json.dumps({"cases": cs}), capture_output=True, text=True)
    if r.returncode:
        print("FAIL node:", r.stderr[-500:])
        return 1
    got = json.loads(r.stdout)
    bad = [i for i, (x, y) in enumerate(zip(want, got)) if x != y]
    print("V4: %s / %s" % (got[0], got[1]))
    print("%d draws (%d without a player), %d differ" % (len(want), want.count(""), len(bad)))
    return 1 if bad or len(got) != len(want) else 0


if __name__ == "__main__":
    sys.exit(main())
