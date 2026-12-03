// Presence in NIKA from the page and the Mini App (specification section 7): the participant's Ed25519 presence key,
// made on this device by WebCrypto and kept in its storage; the key's binding to the signed-in Telegram account; a
// heartbeat every 15 seconds while the page is seen, each answered by the operator's receipt; and transfers signed
// over the recipient, the amount and the new sent total. The bytes of every statement are engine/core.py's (their
// owner); site/check_presence.py runs this file in node and compares them. The service is /api/engine (engine/service.py).
"use strict";
(function (root) {
  var API = "/api/engine";
  var STORE = "nika.key";
  var BEAT = 15000;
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
    beat: function (n) { return cat(enc.encode("NIKA/beat/1"), u64(n)); },
    move: function (to, amount, sent) { return cat(enc.encode("NIKA/move/1"), unhex(to), u64(amount), u64(sent)); },
    receipt: function (n, key) { return cat(enc.encode("NIKA/receipt/1"), u64(n), unhex(key)); },
  };

  function store() { try { return root.localStorage; } catch (e) { return null; } }

  // the presence key of this device: made once, kept as JWK in this device's storage
  function key() {
    var s = store(), kept = s ? s.getItem(STORE) : null, alg = { name: "Ed25519" };
    if (kept) {
      var k = JSON.parse(kept);
      return Promise.all([
        crypto.subtle.importKey("jwk", k.priv, alg, true, ["sign"]),
        crypto.subtle.importKey("jwk", k.pub, alg, true, ["verify"]),
      ]).then(function (p) { return { priv: p[0], pub: p[1], hex: k.hex }; });
    }
    return crypto.subtle.generateKey(alg, true, ["sign", "verify"]).then(function (kp) {
      return Promise.all([crypto.subtle.exportKey("jwk", kp.privateKey), crypto.subtle.exportKey("jwk", kp.publicKey),
                          crypto.subtle.exportKey("raw", kp.publicKey)]).then(function (e) {
        var k = { priv: e[0], pub: e[1], hex: hex(e[2]) };
        if (s) s.setItem(STORE, JSON.stringify(k));
        return { priv: kp.privateKey, pub: kp.publicKey, hex: k.hex };
      });
    });
  }

  function sign(k, bytes) { return crypto.subtle.sign({ name: "Ed25519" }, k.priv, bytes).then(hex); }

  function post(path, body) {
    return fetch(API + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { j.status = r.status; return j; }); });
  }
  function state(k) {
    return fetch(API + "/state" + (k ? "?key=" + k.hex : ""), { cache: "no-store" }).then(function (r) { return r.json(); });
  }

  // presence: bind the key to the session's account, then beat every 15 s while the page is seen
  function start(session, onState) {
    var k = null, timer = null;
    function beat() {
      if (document.hidden) return;
      state(k).then(function (st) {
        if (onState) onState(st);
        if (!st.n || (st.me && st.me.here)) return null;
        return sign(k, statements.beat(st.n)).then(function (sig) {
          return post("/beat", { key: k.hex, n: st.n, sig: sig });
        }).then(function (r) {
          if (r.receipt) {
            var s = store();
            if (s) s.setItem("nika.receipt." + r.n, r.receipt);
          }
          return state(k).then(onState || function () {});
        });
      }).catch(function () {});
    }
    return key().then(function (kk) {
      k = kk;
      return post("/bind", { token: session, key: k.hex });
    }).then(function (r) {
      if (r.status !== 200) throw new Error(r.error || "bind");
      beat();
      timer = setInterval(beat, BEAT);
      document.addEventListener("visibilitychange", beat);
      return { key: k.hex, stop: function () { clearInterval(timer); } };
    });
  }

  // a transfer: amount in units (BigInt); units travel as decimal strings, being above 2^53
  function send(to, amount) {
    var k;
    return key().then(function (kk) { k = kk; return state(k); }).then(function (st) {
      var sent = BigInt(st.me.sent) + BigInt(amount);
      return sign(k, statements.move(to, amount, sent)).then(function (sig) {
        return post("/move", { from: k.hex, to: to, amount: String(amount), sent: String(sent), sig: sig });
      });
    });
  }

  root.nikaPresence = { start: start, send: send, statements: statements, hex: hex };
})(typeof window !== "undefined" ? window : globalThis);
