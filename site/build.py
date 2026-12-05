#!/usr/bin/env python3
"""Build of the site nikaunicorn.one into site/dist/static: one page in three languages, in Montana's style.

Every fact has one owner and the build reads it there (article 8):
- the numbers -- the specification, read by spec.py: its reference program (Appendix B: supply, reward, window, halving periods), its
  genesis G (the parameter table: the clock of the main network starts) and its revision;
- the words -- site/texts.json, every phrase in English, Russian and Chinese;
- the languages and their button -- Montana's lang-switcher.js (the page opens in the system language, English when it
  is none of the three; ?lang= keeps a choice), laid beside the page as it is;
- the palette -- the :root line of Montana's store.css (the gold of the author's sign on black);
- the flame before the name -- the glyph «flame» of Montana's app (Montana-TG glyphs.js), the one of the Pantheon on Fire;
- the back of the coin -- the app's coin-back.jpg (Montana's pyramid), laid beside the page as it is;
- the code of the key to receive with -- the app's qr.js (ISO/IEC 18004, Montana-TG), laid beside the page as it is;
- the bridge to Telegram in the Mini App (full screen, its safe area) -- Telegram's own telegram-web-app.js, as Montana's
  app loads it (Montana-TG host.js), the one script from elsewhere the page allows;
- the bot and the host -- BOT and HOST below; the headers of the page -- HEADERS, which server/deploy.py gives nginx;
- the two networks of the window service -- NETS below: the testnet, whose clock runs now (the author's word 178), and
  the main network, whose clock starts at the specification's G; the page uses the testnet until G, then the main one,
  and server/deploy.py runs one engine per network from the same table.
The page is written in English; texts of the three languages ride in #params and app.js puts the chosen one in place.
Run: python3 -B site/build.py
"""
import html, json, os, re, shutil, sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from spec import SPEC, DRAND, reference, genesis, revision  # noqa: E402  the one reader of the specification
STATIC = os.path.join(HERE, "dist", "static")
MONTANA = "/Users/kh./Python/Nothing/Montana/App/Montana-Messenger/Code/site"
SWITCHER = os.path.join(MONTANA, "lang-switcher.js")
PALETTE = os.path.join(MONTANA, "store.css")
TG = "/Users/kh./Python/Nothing/Montana/App/Montana-TG/Web/site/app"
GLYPHS = os.path.join(TG, "glyphs.js")          # the flame of the Pantheon on Fire
COIN_BACK = os.path.join(TG, "coin-back.jpg")   # the back of the app's coin, Montana's pyramid: the back of the unicorn's
QR = os.path.join(TG, "qr.js")                  # the code of a key, drawn as the app draws it (the wallet's Receive)
BOT = "nikaunicornbot"                      # @nikaunicornbot, its token: keychain montana / TELEGRAM_TOKEN_NIKA
HOST = "nikaunicorn.one"   # the entry: a browser here goes on to the site of its region (the author's word 281)
# the sites of the regions, one page and one engine, one chain (the words 269, 280, 281): the Americas to AMERICAS,
# served by server/deploy.py on Doetinchem beside HOST; all of Eurasia and the rest to EURASIA, served from Moscow by
# server/mirror.py, its /api/ and chains proxied to HOST. The region is the clock zone of the device, not its address.
AMERICAS, EURASIA = "piezoresistance.me", "pzr.me"
ZONES_AMERICAS = ["America/", "US/", "Canada/", "Brazil/", "Chile/", "Mexico/"]
# a name whose zone at Cloudflare still waits for its name servers (Porkbun): not served, its region stays on HOST
PENDING = []
NAMES = [n for n in (HOST, AMERICAS) if n not in PENDING]    # on Doetinchem
MIRRORS = [EURASIA]                                          # on Moscow
SITES = NAMES + MIRRORS
REGIONS = {"entry": HOST, "zones": ZONES_AMERICAS, "americas": HOST if AMERICAS in PENDING else AMERICAS, "rest": EURASIA}
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self' https://telegram.org; style-src 'self' 'unsafe-inline'; img-src 'self'; "
                               "connect-src 'self' https://api.drand.sh; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'self' https://web.telegram.org",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
# the networks: the service's path, the public chain's path, the engine's port, data and unit on the server; the
# testnet's clock starts at its own genesis (12:57 UTC, 4 December 2026; the word 213: start it now; restarted by the word 231: one reward per window, no carry), the main network's at the specification's G
NETS = {
    "test": {"api": "/api/test", "chain": "/test/chain/", "port": 8799, "data": "/var/lib/nika-test", "unit": "nika-engine-test",
             "G": 1796389020},
    "main": {"api": "/api/engine", "chain": "/chain/", "port": 8798, "data": "/var/lib/nika", "unit": "nika-engine",
             "G": None},
}
MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
           "December"],
    "ru": ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября",
           "декабря"],
}
NB = "\u202f"                                 # narrow no-break space between groups of digits


def languages():
    """The codes of the languages, in the order of Montana's switcher (the first is the default)."""
    return re.findall(r'code:"(\w+)"', open(SWITCHER, encoding="utf-8").read())


def palette():
    return re.search(r"^:root\{[^}]*\}$", open(PALETTE, encoding="utf-8").read(), re.M).group(0)


def flame():
    """The glyph «flame» of Montana's app, its strings joined, as an inline svg."""
    m = re.search(r"^\s*flame: ((?:'[^']*'\s*\+?\s*)+),", open(GLYPHS, encoding="utf-8").read(), re.M)
    return ('<svg viewBox="0 0 24 24" aria-hidden="true">' + "".join(re.findall(r"'([^']*)'", m.group(1))) + "</svg>")


def number(x, lang):
    return "{:,}".format(x).replace(",", NB) if lang else str(x)


def nika(units, U, lang):
    whole, frac = divmod(units, U)
    point = "," if lang == "ru" else "."
    return number(whole, lang) + (point + ("%09d" % frac).rstrip("0") if frac else "")


def date(d, lang):
    if lang == "zh":
        return "%d年%d月%d日" % (d.year, d.month, d.day)
    return "%d %s %d" % (d.day, MONTHS[lang][d.month - 1], d.year)


def schedule():
    """The halving table of the specification for its genesis: rows (k, start, reward in units) and the sums."""
    ns = reference()
    U, S, R, M = ns["U"], ns["S"], ns["R"], ns["MONTHS"]
    y, m = genesis()
    first = ns["periods"](y, m)
    n = len(first) - 1                                    # periods with a reward

    def start(k):
        yy, mm = divmod(m - 1 + M * k, 12)
        return datetime(y + yy, mm + 1, 1, tzinfo=timezone.utc)

    total = sum((first[k + 1] - first[k]) * (R // 2**k) for k in range(n))
    year = sum((first[k + 1] - first[k]) * (R // 2**k) for k in range(12 // M))
    shown = list(range(6)) + [None] + [n - 2, n - 1, n]
    rows = [None if k is None else (k, start(k), R // 2**k if k in range(n) else 0) for k in shown]
    return ns, n, rows, total, year, start(0)


def texts():
    """Every phrase in every language, its numbers filled from the specification: {lang: {key: text}}."""
    ns, n, rows, total, year, g = schedule()
    U, S, R, W, M = ns["U"], ns["S"], ns["R"], ns["W"], ns["MONTHS"]
    words = json.load(open(os.path.join(HERE, "texts.json"), encoding="utf-8"))
    out = {}
    for lang in languages():
        fill = {"supply": number(S // U, lang), "reward": number(R // U, lang), "window": str(W), "months": str(M),
                "periods": str(n), "years": str(M * n // 12), "taps": str(ns["TAPS"]), "genesis": date(g, lang) + ", 00:00 UTC", "bot": BOT,
                "rev": revision(), "entry": REGIONS["entry"], "eurasia": REGIONS["rest"], "americas": REGIONS["americas"]}
        t = {}
        for key, by in words.items():
            s = by[lang]
            for k, v in fill.items():
                s = s.replace("{%s}" % k, v)
            t[key] = s
        t.update({"n_supply": fill["supply"], "n_reward": fill["reward"], "n_bank": fill["reward"] + " NIKA",
                  "n_year": nika(year, U, lang) + " NIKA", "n_total": nika(total, U, lang) + " NIKA",
                  "n_never": nika(S - total, U, lang) + " NIKA"})
        for row in rows:
            if row:
                k, d, r = row
                t["p%dd" % k], t["p%dr" % k] = date(d, lang), nika(r, U, lang) if r else "0"
        out[lang] = t
    return out, rows, ns, g


def page():
    """index.html with the English words in place and the texts of all languages in #params."""
    words, rows, ns, g = texts()
    first = languages()[0]
    trs = []
    for row in rows:
        if row is None:
            trs.append('<tr class="gap"><td>…</td><td></td><td></td></tr>')
        else:
            k = row[0]
            trs.append('<tr><td>%d</td><td data-t="p%dd"></td><td data-t="p%dr"></td></tr>' % (k, k, k))
    src = open(os.path.join(HERE, "index.html"), encoding="utf-8").read()
    params = {"U": str(ns["U"]), "W": ns["W"], "TAPS": ns["TAPS"], "genesis": g.isoformat().replace("+00:00", "Z"), "drand": DRAND, "bot": BOT,
              "nets": {k: {"api": v["api"], "chain": v["chain"]} for k, v in NETS.items()}, "regions": REGIONS, "texts": words}
    src = src.replace("{{table}}", "".join(trs)).replace("{{bot}}", BOT).replace("{{host}}", HOST).replace("{{flame}}", flame())
    src = src.replace("{{params_json}}", json.dumps(params, ensure_ascii=False).replace("</", "<\\/"))
    eng = words[first]
    missing = []

    def put(m):
        key = m.group(2)
        if key not in eng:
            missing.append(key)
            return m.group(0)
        return m.group(1) + html.escape(eng[key], quote=False) + m.group(3)

    src = re.sub(r'(<[a-z0-9]+ [^>]*data-t="(\w+)"[^>]*>)(</)', put, src)
    for key in ("title", "desc"):
        src = src.replace("{{%s}}" % key, html.escape(eng[key]))
    left = re.findall(r"\{\{\w+\}\}", src)
    assert not left and not missing, (left, missing)
    return src


def story(path):
    """The picture of a story from the Mini App (the words 315-316): the coin, icon.png, on black in the gold of the page,
    the name and the bot under it; 1080 x 1920, as Telegram's stories are."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    w, h = 1080, 1920
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    ImageDraw.Draw(glow).ellipse((140, 380, 940, 1180), fill=(150, 104, 30))
    im = glow.filter(ImageFilter.GaussianBlur(120))
    coin = Image.open(os.path.join(HERE, "icon.png")).convert("RGB").resize((660, 660), Image.LANCZOS)
    round_ = Image.new("L", (660 * 4, 660 * 4), 0)          # the coin is round, as the page draws it
    ImageDraw.Draw(round_).ellipse((0, 0, 660 * 4 - 1, 660 * 4 - 1), fill=255)
    im.paste(coin, ((w - 660) // 2, 450), round_.resize((660, 660), Image.LANCZOS))
    ImageDraw.Draw(im).ellipse(((w - 660) // 2 - 2, 448, (w + 660) // 2 + 2, 1112), outline=(208, 160, 76), width=4)
    d = ImageDraw.Draw(im)

    def font(size):
        for f in ("/System/Library/Fonts/Supplemental/Georgia.ttf", "/System/Library/Fonts/NewYork.ttf"):
            if os.path.exists(f):
                return ImageFont.truetype(f, size)
        return ImageFont.load_default()
    for text, size, y, colour in (("Nika Unicorn", 104, 1230, (240, 200, 120)), ("NIKA", 64, 1380, (208, 160, 76)),
                                  ("t.me/" + BOT, 48, 1700, (200, 200, 200))):
        f = font(size)
        d.text(((w - d.textlength(text, font=f)) / 2, y), text, font=f, fill=colour)
    im.save(path, "JPEG", quality=88)


def build():
    if os.path.isdir(STATIC):
        shutil.rmtree(STATIC)
    os.makedirs(STATIC)
    open(os.path.join(STATIC, "index.html"), "w", encoding="utf-8").write(page())
    style = open(os.path.join(HERE, "style.css"), encoding="utf-8").read()
    open(os.path.join(STATIC, "style.css"), "w", encoding="utf-8").write(
        "/* palette: Montana's store.css */\n" + palette() + "\n" + style)
    for name in ("app.js", "fire.js", "draw.js", "presence.js", "icon.png"):
        shutil.copyfile(os.path.join(HERE, name), os.path.join(STATIC, name))
    story(os.path.join(STATIC, "story.jpg"))
    shutil.copyfile(SWITCHER, os.path.join(STATIC, "lang-switcher.js"))
    shutil.copyfile(COIN_BACK, os.path.join(STATIC, "coin-back.jpg"))
    shutil.copyfile(QR, os.path.join(STATIC, "qr.js"))
    shutil.copyfile(SPEC, os.path.join(STATIC, "spec.txt"))
    return STATIC


if __name__ == "__main__":
    print("built", build(), sorted(os.listdir(STATIC)))
