// Presence and the game of NIKA from the page and the Mini App (specification section 7): the Ed25519 presence key of
// the signed-in Telegram account, kept by the service (the author's word 290) and given to every device and address of
// the account at its sign-in, so the Mini App, a browser and a mirror play as one; the count of unicorns of the open window (tap(), called by fire.js for every tap it counts), sent in a signed
// heartbeat as it grows and every 15 seconds while the page is seen, never above the cap of the moment by the service's
// clock, each answered by the operator's receipt of the count; and transfers signed over the recipient, the amount and the
// new sent total. The bytes of every statement are engine/core.py's (their owner); site/check_presence.py runs this file in
// node and compares them. The service is engine/service.py, under the path of the network the page uses (use(api): the
// testnet until the main network's clock starts, site/build.py NETS); the window, the cap and the clock are the service's
// (/state: G, W, taps, t).
"use strict";
(function (root) {
  var API = "/api/engine";
  function use(api) { API = api; }
  var STORE = "nika.key";   // a key this device made before the service kept the account's: given to it once
  var KEEP = 15000;   // a heartbeat at least this often while the page is seen
  var STEP = 700;     // and while the count grows, at most this often
  var LOOK = 2000;    // the window's leading count and those present, read this often
  var MARGIN = 0.3;   // seconds the cap is read early, for the clock's error
  var enc = new TextEncoder();

  function hex(bytes) { return Array.prototype.map.call(new Uint8Array(bytes), function (b) { return (b + 256).toString(16).slice(1); }).join(""); }
  function unhex(s) { var a = new Uint8Array(s.length / 2); for (var i = 0; i < a.length; i++) a[i] = parseInt(s.substr(2 * i, 2), 16); return a; }
  function u64(x) { var a = new Uint8Array(8), v = BigInt(x); for (var i = 7; i >= 0; i--) { a[i] = Number(v & 255n); v >>= 8n; } return a; }
  function cat() {
    var parts = Array.prototype.slice.call(arguments), n = 0, off = 0;
    parts.forEach(function (p) { n += p.length; });
    var out = new Uint8Array(n);
    parts.forEach(function (p) { out.set(p, off); off += p.length; });
    return out;
  }

  // the statements, byte for byte as engine/core.py writes them
  var statements = {
    beat: function (n, count) { return cat(enc.encode("NIKA/beat/2"), u64(n), u64(count)); },
    move: function (to, amount, sent) { return cat(enc.encode("NIKA/move/1"), unhex(to), u64(amount), u64(sent)); },
    sent: function (g, sent) { return cat(enc.encode("NIKA/sent/1"), u64(g), u64(sent)); },
    receipt: function (n, key, count) { return cat(enc.encode("NIKA/receipt/2"), u64(n), unhex(key), u64(count)); },
  };

  function store() { try { return root.localStorage; } catch (e) { return null; } }

  function b64u(bytes) {
    var s = "";
    bytes.forEach(function (b) { s += String.fromCharCode(b); });
    return btoa(s).replace(/[+]/g, "-").replace(/[/]/g, "_").replace(/=+$/, "");
  }
  function unb64u(s) {
    var b = atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), a = new Uint8Array(b.length);
    for (var i = 0; i < a.length; i++) a[i] = b.charCodeAt(i);
    return a;
  }

  // the account's key: the service gives it to the signed-in session (with this device's old key, if it made one, to
  // keep); it signs here and is held in memory only
  function account(session) {
    var s = store(), kept = s ? s.getItem(STORE) : null, old = kept ? JSON.parse(kept) : null;
    return post("/bind", { token: session, seed: old ? hex(unb64u(old.priv.d)) : "" }).then(function (r) {
      if (r.status !== 200) throw new Error(r.error ? r.error : "bind");
      if (old ? old.hex === r.key : false) s.removeItem(STORE);
      var jwk = { kty: "OKP", crv: "Ed25519", d: b64u(unhex(r.seed)), x: b64u(unhex(r.key)), ext: false };
      return crypto.subtle.importKey("jwk", jwk, { name: "Ed25519" }, false, ["sign"]).then(function (priv) {
        return { priv: priv, hex: r.key };
      });
    });
  }

  function sign(k, bytes) { return crypto.subtle.sign({ name: "Ed25519" }, k.priv, bytes).then(hex); }

  function post(path, body) {
    return fetch(API + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { j.status = r.status; return j; }); });
  }

  // the clock of the service: its window, its cap and its time, the skew of this device's clock measured at every read
  var clock = { G: 0, W: 60, taps: 13, skew: 0, known: false };
  function state(k) {
    var t0 = Date.now();
    return fetch(API + "/state" + (k ? "?key=" + k.hex : ""), { cache: "no-store" }).then(function (r) { return r.json(); })
      .then(function (st) {
        if (st.t) {
          clock.skew = st.t - (t0 + Date.now()) / 2000;
          clock.G = st.G; clock.W = st.W; clock.taps = st.taps; clock.known = true;
        }
        return st;
      });
  }
  function now() { return Date.now() / 1000 + clock.skew; }
  // the window of the moment: the service's once it has answered, the UTC minute before (a window opens on a minute)
  function windowAt(t) {
    if (!clock.known) return Math.floor(t / 60);
    return t < clock.G ? 0 : Math.floor((t - clock.G) / clock.W) + 1;
  }
  function cap(n, t) {
    var open = clock.G + (n - 1) * clock.W;
    return clock.taps * Math.min(clock.W, Math.max(0, Math.floor(t - open - MARGIN)) + 1);
  }

  // the game: the unicorns of the open window on this device, and what the operator accepted of them
  var game = { n: -1, count: 0, accepted: 0, sending: false, last: 0, k: null, onCount: null };
  function roll() {
    var n = windowAt(now());
    if (n !== game.n) { game.n = n; game.count = 0; game.accepted = 0; game.last = 0; }
    return n;
  }
  function tap() {
    roll();
    game.count++;
    if (game.onCount) game.onCount(game.count);
    return game.count;
  }
  function count() { roll(); return game.count; }

  function beat() {
    var k = game.k, n = roll();
    if (!k ? true : !n ? true : !clock.known ? true : game.sending ? true : document.hidden) return;
    var c = Math.min(game.count, cap(n, now())), t = Date.now();
    var due = game.last === 0 ? true : t - game.last >= KEEP ? true : c > game.accepted && t - game.last >= STEP;
    if (!due) return;
    game.sending = true;
    game.last = t;
    sign(k, statements.beat(n, c)).then(function (sig) {
      return post("/beat", { key: k.hex, n: n, count: c, sig: sig });
    }).then(function (r) {
      if (r.n === game.n && typeof r.count === "number") game.accepted = Math.max(game.accepted, r.count);
      if (r.receipt) {
        var s = store();
        if (s) s.setItem("nika.receipt", JSON.stringify({ n: r.n, count: r.count, receipt: r.receipt }));
      }
      if (r.status === 409 && r.n !== undefined && r.n !== n) return state(k);   // the clocks parted: read the service again
      return null;
    }).catch(function () {}).then(function () { game.sending = false; });
  }

  // the window as the service sees it -- its leading count, those present, its pot and, once bound, this key's own --
  // read every 2 s while the page is seen, signed in or not
  function look(onState) {
    function go() {
      if (document.hidden) return;
      state(game.k).then(onState).catch(function () { onState(null); });
    }
    go();
    setInterval(go, LOOK);
    document.addEventListener("visibilitychange", go);
  }

  // presence: bind the key to the session's account, then play: beats as the count grows and every 15 s
  function start(session, onState) {
    var timer = 0;
    return account(session).then(function (kk) {
      game.k = kk;
      return state(game.k);
    }).then(function (st) {
      if (onState) onState(st);
      timer = setInterval(beat, 250);
      beat();
      return { key: game.k.hex, stop: function () { clearInterval(timer); game.k = null; } };
    });
  }

  // a transfer: amount in units (BigInt); units travel as decimal strings, being above 2^53. The key signs the move
  // and, for the entitlement tree on TON, its new sent total on the network of the service's genesis
  function send(to, amount) {
    var k = game.k;
    if (!k) return Promise.reject(new Error("not signed in"));
    return state(k).then(function (st) {
      var sent = BigInt(st.me.sent) + BigInt(amount);
      return Promise.all([sign(k, statements.move(to, amount, sent)), sign(k, statements.sent(st.G, sent))]).then(function (s) {
        return post("/move", { from: k.hex, to: to, amount: String(amount), sent: String(sent), sig: s[0], sentsig: s[1] });
      });
    });
  }

  function onCount(f) { game.onCount = f; }

  root.nikaPresence = { start: start, look: look, send: send, use: use, tap: tap, count: count, onCount: onCount,
                        statements: statements, hex: hex };
})(typeof window !== "undefined" ? window : globalThis);
