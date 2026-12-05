#!/usr/bin/env python3
"""Sign-in of nikaunicorn.one through the bot @nikaunicornbot: the service under https://nikaunicorn.one/api/.

Two ways in, one session:
- on the site: the button opens the bot (t.me/nikaunicornbot?start=login); the bot answers /start with a button back to
  the site, SITE/#login=TOKEN (ten minutes); the page trades it at /login for a session;
- in the Mini App: the page sends its launch data (initData) to /miniapp; the service checks Telegram's signature of it
  with the token of the bot and gives a session.
A token is base64url(JSON {k, u, exp}) "." base64url(HMAC-SHA256(NIKA_SESSION_KEY, that)): nothing is stored, the key
lives only here. /me tells the user of a session. The bot's webhook (/bot) answers in the webhook's reply itself and is
pointed here by this service at start, so its secret never leaves the server. No access log.
The page and this service share one origin, so no CORS. Environment: NIKA_BOT_TOKEN, NIKA_SESSION_KEY (hex),
NIKA_WEBHOOK_SECRET, NIKA_SITE, NIKA_PORT, NIKA_TEXTS, NIKA_BOT, NIKA_GENESIS, NIKA_STATES (server/deploy.py writes them).
"""
import base64, hashlib, hmac, json, os, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BOT = os.environ["NIKA_BOT_TOKEN"]
KEY = bytes.fromhex(os.environ["NIKA_SESSION_KEY"])
HOOK = os.environ["NIKA_WEBHOOK_SECRET"].encode()
SITE = os.environ["NIKA_SITE"]                       # site/build.py HOST, its one owner
# the site and its mirrors (site/build.py SITES): the bot's way in goes back to the one the page named, /start login-HOST
SITES = os.environ.get("NIKA_SITES", SITE).split()
API = SITE + "/api"                                  # nginx gives this service the path /api/ of the site
PORT = int(os.environ.get("NIKA_PORT", "8797"))
# the bot's words in every language of the site: {"default": code, "texts": {code: {key: text}}}, the bot_* phrases of
# site/texts.json that server/deploy.py lays beside this file
WORDS = json.load(open(os.environ.get("NIKA_TEXTS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "texts.json")),
                       encoding="utf-8"))
# the bot's name and the window engines (site/build.py BOT, NETS): the accounts in the coin are read from the engine of the
# network the page plays on -- the testnet until the main clock's G, the main one after it (site/app.js NET)
NAME = os.environ["NIKA_BOT"]
GENESIS = int(os.environ.get("NIKA_GENESIS", "0"))
STATES = os.environ.get("NIKA_STATES", "").split()        # the testnet's /state, the main one's
LOGIN_TTL, SESSION_TTL, INIT_TTL = 600, 30 * 86400, 86400
LIMIT = 16384
FIELDS = ("id", "first_name", "last_name", "username")


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def mac(p):
    return hmac.new(KEY, p.encode(), hashlib.sha256).digest()


def person(user):
    return {f: user[f] for f in FIELDS if user.get(f)}


def seal(kind, user, ttl):
    body = {"k": kind, "u": person(user), "exp": int(time.time()) + ttl}
    p = b64(json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode())
    return p + "." + b64(mac(p))


def opened(token, kind):
    """The user of a token of this kind; None for a wrong signature, a wrong kind or an expired token."""
    try:
        p, s = token.split(".")
        if not hmac.compare_digest(unb64(s), mac(p)):
            return None
        body = json.loads(unb64(p))
    except (ValueError, TypeError):
        return None
    if body.get("k") != kind or time.time() >= body.get("exp", 0):
        return None
    return body.get("u")


def miniapp_user(init):
    """The user of the Mini App's launch data, if Telegram signed it for this bot and it is fresh (Telegram Mini Apps,
    validating data received via the Mini App: HMAC-SHA256 of the sorted fields by HMAC-SHA256("WebAppData", token))."""
    try:
        data = dict(urllib.parse.parse_qsl(init, keep_blank_values=True, strict_parsing=True))
        got = data.pop("hash")
        check = "\n".join("%s=%s" % kv for kv in sorted(data.items()))
        secret = hmac.new(b"WebAppData", BOT.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(hmac.new(secret, check.encode(), hashlib.sha256).hexdigest(), got):
            return None
        if time.time() - int(data["auth_date"]) > INIT_TTL:
            return None
        return json.loads(data["user"])
    except (KeyError, ValueError, TypeError):
        return None


def accounts():
    """The Telegram accounts bound in the engine the page plays on now, or None when it does not answer."""
    if len(STATES) != 2:
        return None
    try:
        url = STATES[0] if time.time() < GENESIS else STATES[1]
        return int(json.load(urllib.request.urlopen(url, timeout=2))["accounts"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def share(text):
    """The link that offers the bot to the friends of the one who taps it, with the words of the invitation."""
    return "https://t.me/share/url?" + urllib.parse.urlencode({"url": "https://t.me/" + NAME, "text": text})


def answer(update):
    """The bot's answer to an update, as the method in the webhook's reply: /start in a private chat -- where one is (the
    game and its sites) and the way in, the Mini App and the site, in the user's language (Telegram's language_code; the
    site's default when it is none of the site's)."""
    msg = update.get("message") or {}
    chat, user, text = msg.get("chat") or {}, msg.get("from") or {}, msg.get("text") or ""
    if chat.get("type") != "private" or not user.get("id") or not text.startswith("/start"):
        return {}
    code = str(user.get("language_code") or "")[:2]
    if code not in WORDS["texts"]:
        code = WORDS["default"]
    say = WORDS["texts"][code]
    came = "https://" + text.partition(" login-")[2].strip().replace("_", ".")
    page = (came if came in SITES else SITE) + "/?lang=" + code
    n = accounts()
    count = "" if n is None else say["bot_count"].replace("{accounts}", str(n))
    hi = say["bot_hi"].replace("{name}", user.get("first_name", "")).replace("{minutes}", str(LOGIN_TTL // 60)) \
        .replace("{count}", count)
    # the Mini App first (the author's word 307), then the invitation of friends (315-316): the welcome says where one is,
    # why the coin is minted and how many are in it
    return {"method": "sendMessage", "chat_id": chat["id"], "text": hi,
            "reply_markup": {"inline_keyboard": [[{"text": say["bot_app"], "web_app": {"url": page}}],
                                                 [{"text": say["bot_share"], "url": share(say["share_text"])}],
                                                 [{"text": say["bot_in"], "url": page + "#login=" + seal("login", user, LOGIN_TTL)}]]}}


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "nika", ""

    def log_message(self, *args):
        pass

    def reply(self, code, body=None):
        data = json.dumps(body or {}, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n not in range(1, LIMIT):
            return self.reply(413, {"error": "body"})
        try:
            body = json.loads(self.rfile.read(n))
        except ValueError:
            return self.reply(400, {"error": "json"})
        if not isinstance(body, dict):
            return self.reply(400, {"error": "json"})
        if self.path == "/bot":
            if not hmac.compare_digest(self.headers.get("X-Telegram-Bot-Api-Secret-Token", "").encode(), HOOK):
                return self.reply(403)
            return self.reply(200, answer(body))
        token = str(body.get("token", ""))
        if self.path == "/miniapp":
            user = miniapp_user(str(body.get("initData", "")))
        elif self.path == "/login":
            user = opened(token, "login")
        elif self.path == "/me":
            user = opened(token, "session")
        else:
            return self.reply(404, {"error": "not found"})
        if not user:
            return self.reply(401, {"error": "not signed in"})
        out = {"user": person(user)}
        if self.path != "/me":
            out["session"] = seal("session", user, SESSION_TTL)
        self.reply(200, out)


def webhook():
    """Point the bot's webhook here once the name answers; retried every 30 s."""
    q = json.dumps({"url": API + "/bot", "secret_token": HOOK.decode(), "allowed_updates": ["message"]}).encode()
    while True:
        try:
            rq = urllib.request.Request("https://api.telegram.org/bot%s/setWebhook" % BOT, data=q,
                                        headers={"Content-Type": "application/json"})
            if json.load(urllib.request.urlopen(rq, timeout=30)).get("ok"):
                print("webhook", API + "/bot", flush=True)
                return
        except Exception as e:
            print("webhook not yet:", type(e).__name__, flush=True)
        time.sleep(30)


if __name__ == "__main__":
    if os.environ.get("NIKA_WEBHOOK", "1") == "1":
        threading.Thread(target=webhook, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
