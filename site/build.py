#!/usr/bin/env python3
"""Build of the site nikaunicorn.one: one Cloudflare Worker that serves the page, its script, its style, the icon and
the specification.

Every number of the page is read from its one owner, the specification: the reference program of Appendix B (supply,
reward, window, halving periods) and the genesis of Appendix A; the build runs that program and fills the template.
Run: python3 -B site/build.py -- writes site/dist/worker.js (Cloudflare Worker) and site/dist/static/ (any static host,
GitHub Pages now; its CNAME names the host).
"""
import base64, json, os, re
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = os.path.join(os.path.dirname(HERE), "NIKA_Specification_v2.1.md")
DIST = os.path.join(HERE, "dist", "worker.js")
STATIC = os.path.join(HERE, "dist", "static")
BOT = "nikaunicornbot"                      # @nikaunicornbot, its token: keychain montana / TELEGRAM_TOKEN_NIKA
HOST = "nikaunicorn.one"
# drand quicknet [DRAND]: chain hash, genesis time and period of the network, as drand publishes them in /info
DRAND = {"chain": "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971", "genesis": 1692803367, "period": 3}
MONTHS_RU = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
             "ноября", "декабря"]
NB = " "


def spec_lines():
    return open(SPEC, encoding="utf-8").read().split("\n")


def reference():
    """The reference program of the specification, run: its names (U, S, R, W, periods, draw, ...)."""
    lines = spec_lines()
    a = lines.index("Appendix B. The reference program")
    b = lines.index("Appendix C. Glossary", a)
    prog = "\n".join(l[4:] for l in lines[a + 2:b] if l.startswith("    ") or not l)
    ns = {}
    exec(compile(prog, "Appendix B", "exec"), ns)
    return ns


def genesis():
    """The genesis of the specification's vectors (Appendix A): year and month."""
    t = " ".join(spec_lines())
    m = re.search(r"genesis G at 00:00 UTC on 1 (\w+) (\d{4})", t)
    month = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"].index(m.group(1)) + 1
    return int(m.group(2)), month


def revision():
    return re.search(r"revision (\d+\.\d+)", " ".join(spec_lines())).group(1)


def group(x):
    return "{:,}".format(x).replace(",", NB)


def nika(units, U):
    whole, frac = divmod(units, U)
    return group(whole) + ("," + ("%09d" % frac).rstrip("0") if frac else "")


def params():
    ns = reference()
    U, S, R, W, M = ns["U"], ns["S"], ns["R"], ns["W"], ns["MONTHS"]
    y, m = genesis()
    first = ns["periods"](y, m)
    n = len(first) - 1                                    # periods with a reward

    def start(k):
        yy, mm = divmod(m - 1 + M * k, 12)
        return datetime(y + yy, mm + 1, 1, tzinfo=timezone.utc)

    total = sum((first[k + 1] - first[k]) * (R // 2**k) for k in range(n))
    year = sum((first[k + 1] - first[k]) * (R // 2**k) for k in range(12 // M))
    shown = list(range(6)) + [None] + [n - 2, n - 1, n]
    rows = []
    for k in shown:
        if k is None:
            rows.append("<tr class=\"gap\"><td>…</td><td></td><td></td></tr>")
            continue
        d = start(k)
        r = R // 2**k if k in range(n) else 0
        rows.append("<tr><td>%d</td><td>%d %s %d</td><td>%s</td></tr>" % (k, d.day, MONTHS_RU[d.month - 1], d.year,
                                                                         nika(r, U) if r else "0"))
    g = start(0)
    return {
        "supply": group(S // U), "reward": group(R // U), "window": str(W), "months": str(M), "periods": str(n),
        "years": str(M * n // 12), "first_year": nika(year, U), "total": nika(total, U), "never": nika(S - total, U),
        "genesis_text": "%d %s %d, 00:00 UTC" % (g.day, MONTHS_RU[g.month - 1], g.year), "table": "".join(rows),
        "bot": BOT, "rev": revision(), "csp": HEADERS["Content-Security-Policy"].replace("; frame-ancestors 'self' https://web.telegram.org", ""),
        "params_json": json.dumps({"U": str(U), "W": W, "genesis": g.isoformat().replace("+00:00", "Z"),
                                   "drand": DRAND}),
    }


def page():
    html = open(os.path.join(HERE, "index.html"), encoding="utf-8").read()
    for k, v in params().items():
        html = html.replace("{{%s}}" % k, v)
    left = re.findall(r"\{\{\w+\}\}", html)
    assert not left, left
    return html


HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
                               "connect-src https://api.drand.sh; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'self' https://web.telegram.org",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "public, max-age=300",
}

WORKER = """// Built by site/build.py from site/ and the specification; do not edit -- edit the sources and build again.
const FILES = %s;
const HEADERS = %s;
const HOST = %s;

function bytes(b64) {
  const s = atob(b64), out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (url.hostname !== HOST) return Response.redirect("https://" + HOST + url.pathname, 301);
    const f = FILES[url.pathname];
    if (!f) return new Response("not found\\n", { status: 404, headers: { "Content-Type": "text/plain; charset=utf-8" } });
    const headers = Object.assign({ "Content-Type": f[0] }, HEADERS);
    return new Response(f[2] ? bytes(f[1]) : f[1], { headers: headers });
  },
};
"""


def build():
    def text(name):
        return open(os.path.join(HERE, name), encoding="utf-8").read()
    files = {
        "/": ["text/html; charset=utf-8", page(), False],
        "/style.css": ["text/css; charset=utf-8", text("style.css"), False],
        "/app.js": ["text/javascript; charset=utf-8", text("app.js"), False],
        "/draw.js": ["text/javascript; charset=utf-8", text("draw.js"), False],
        "/spec.txt": ["text/plain; charset=utf-8", open(SPEC, encoding="utf-8").read(), False],
        "/icon.png": ["image/png", base64.b64encode(open(os.path.join(HERE, "icon.png"), "rb").read()).decode(), True],
    }
    js = WORKER % (json.dumps(files, ensure_ascii=False), json.dumps(HEADERS), json.dumps(HOST))
    os.makedirs(STATIC, exist_ok=True)
    open(DIST, "w", encoding="utf-8").write(js)
    for path, (ctype, body, binary) in files.items():
        name = os.path.join(STATIC, "index.html" if path == "/" else path[1:])
        open(name, "wb").write(base64.b64decode(body) if binary else body.encode("utf-8"))
    open(os.path.join(STATIC, "CNAME"), "w").write(HOST + "\n")
    return js


if __name__ == "__main__":
    js = build()
    print("worker.js", len(js.encode()), "bytes")
