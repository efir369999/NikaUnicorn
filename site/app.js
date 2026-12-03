// The page of nikaunicorn.one: its words in the chosen language, the clock of the window, the drand beacon, the draw anyone
// can check and the sign-in through the bot. The numbers and the words come in #params (site/build.py); the language is
// Montana's switcher's (MT_pickLang, and MT_setLang here says the page again); the draw is nikaDraw of draw.js; the
// sign-in is the service under /api (server/auth.py), and its corner, top left, is the person's own; the coin's fire and
// the coins rising as a window closes are fire.js (window.nikaRise); presence in the windows, the balance and transfers
// are presence.js (window.nikaPresence) against the window service under /api/engine (engine/service.py).
"use strict";
(function () {
  var P = JSON.parse(document.getElementById("params").textContent);
  var U = BigInt(P.U);
  var BEACON = "https://api.drand.sh/" + P.drand.chain + "/public/";
  var SESSION = "nika.session";
  var T = words(window.MT_pickLang ? window.MT_pickLang() : "en");
  var edited = false, lastMinute = -1, inside = false;

  function words(code) { return P.texts[code] ? P.texts[code] : P.texts.en; }
  function $(id) { return document.getElementById(id); }
  function pad(x) { return (x < 10 ? "0" : "") + x; }
  function hhmm(sec) { var d = new Date(sec * 1000); return pad(d.getUTCHours()) + ":" + pad(d.getUTCMinutes()); }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  // words: an element speaks by its key (data-t) and its values (data-a-NAME); a new language says every element again
  function say(key, args) {
    var s = T[key] === undefined ? key : T[key];
    Object.keys(args ? args : {}).forEach(function (k) { s = s.split("{" + k + "}").join(String(args[k])); });
    return s;
  }
  function tell(e, key, args) {
    e.setAttribute("data-t", key);
    Object.keys(args ? args : {}).forEach(function (k) { e.setAttribute("data-a-" + k, args[k]); });
    e.textContent = say(key, args);
  }
  function apply() {
    document.title = T.title;
    var all = document.querySelectorAll("[data-t]");
    for (var i = 0; i < all.length; i++) {
      var e = all[i], args = {};
      for (var j = 0; j < e.attributes.length; j++) {
        var a = e.attributes[j];
        if (a.name.indexOf("data-a-") === 0) args[a.name.slice(7)] = a.value;
      }
      e.textContent = say(e.getAttribute("data-t"), args);
    }
  }
  window.MT_setLang = function (code) {
    T = words(code);
    apply();
    if (!$("result").hidden) run();
  };

  // the clock: a window is one UTC minute
  function tick() {
    var now = Date.now() / 1000, s = Math.floor(now), open = s - s % P.W;
    $("utc").textContent = hhmm(open) + " UTC";
    $("left").textContent = P.W - (s - open);
    $("bar").style.width = ((now - open) / P.W * 100).toFixed(2) + "%";
    if (open !== lastMinute) {
      if (lastMinute >= 0) {
        closed(lastMinute, open);
        if (window.nikaRise) window.nikaRise();
      }
      lastMinute = open;
    }
    var g = Math.floor((Date.parse(P.genesis) - Date.now()) / 60000);
    if (g > 0) tell($("to-genesis"), "h_span", { d: Math.floor(g / 1440), h: Math.floor(g % 1440 / 60), m: g % 60 });
    else tell($("to-genesis"), "h_came");
  }

  // the beacon: the first round whose time is at least the close of the window (Definition 3, Δ = 0 here)
  function roundAt(sec) { return Math.ceil((sec - P.drand.genesis) / P.drand.period) + 1; }
  function roundTime(r) { return P.drand.genesis + (r - 1) * P.drand.period; }
  function fetchRound(r) {
    return fetch(BEACON + r, { cache: "no-store" }).then(function (x) {
      if (!x.ok) throw new Error("drand " + x.status);
      return x.json();
    });
  }
  function showLatest() {
    fetchRound("latest").then(function (j) {
      $("round").removeAttribute("data-t");
      $("round").textContent = j.round;
      $("beta").textContent = j.randomness.slice(0, 16) + "…";
      if (!$("f-beta").value) { $("f-beta").value = j.randomness; run(); }
    }).catch(function () { tell($("round"), "w_offline"); });
  }
  function closed(open, close) {
    var r = roundAt(close), wait = Math.max(0, (roundTime(r) + 1.5) * 1000 - Date.now());
    setTimeout(function () {
      fetchRound(r).then(function (j) {
        tell($("closed"), "w_closed", { time: hhmm(open), r: j.round, b: j.randomness.slice(0, 16) });
        if (!edited) { $("f-beta").value = j.randomness; run(); }
      }).catch(function () { tell($("closed"), "w_pending", { r: r }); });
    }, wait);
  }

  // the draw anyone can check
  function fail(key, args) { var e = new Error(key); e.key = key; e.args = args; return e; }
  function units(text) {
    if (!/^\d+(\.\d{1,9})?$/.test(text)) throw fail("e_balance", { b: text });
    var p = text.split(".");
    return BigInt(p[0]) * U + BigInt(((p[1] ? p[1] : "") + "000000000").slice(0, 9));
  }
  function members(text) {
    var m = new Map();
    text.split("\n").forEach(function (line) {
      var t = line.trim().split(/\s+/);
      if (!t[0]) return;
      if (m.has(t[0])) throw fail("e_twice", { id: t[0] });
      m.set(t[0], units(t.length > 1 ? t[1].replace(",", ".") : "0"));
    });
    return m;
  }
  function percent(w, total) { return (Number(w * 1000000n / total) / 10000).toFixed(2) + " %"; }
  function failure(e) { return e.key ? say(e.key, e.args) : e.message === "beta" ? say("e_beta") : e.message; }
  function run() {
    var out = $("result");
    out.hidden = false;
    out.textContent = "";
    var set, n;
    try {
      set = members($("f-set").value);
      n = $("f-n").value.trim();
      if (!/^\d+$/.test(n)) throw fail("e_n");
      if (!set.size) throw fail("e_empty");
    } catch (e) { out.appendChild(el("p", "err", failure(e))); return; }
    nikaDraw($("f-beta").value, n, set, U).then(function (r) {
      out.appendChild(el("p", "win", say("v_win", { id: r.winner })));
      out.appendChild(el("p", "small", say("v_x", { x: r.x, t: r.total })));
      var t = el("table"), head = el("tr");
      ["v_who", "v_weight", "v_chance"].forEach(function (h) { head.appendChild(el("th", "", say(h))); });
      t.appendChild(head);
      r.rows.forEach(function (row) {
        var tr = el("tr");
        tr.appendChild(el("td", "", row.id));
        tr.appendChild(el("td", "", String(row.weight)));
        tr.appendChild(el("td", "", percent(row.weight, r.total)));
        t.appendChild(tr);
      });
      var box = el("div", "scroll");
      box.appendChild(t);
      out.appendChild(box);
    }).catch(function (e) { out.appendChild(el("p", "err", failure(e))); });
  }

  // the sign-in through the bot: Telegram's signature is checked by the service, which gives a session kept here.
  // Two ways in: the Mini App's launch data (tgWebAppData in the hash), or the bot's link back here (#login=TOKEN).
  function api(path, body) {
    return fetch("/api" + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (x) {
        if (!x.ok) throw new Error(String(x.status));
        return x.json();
      });
  }
  // the corner: «Sign in» with the figure of a person until the bot vouches, then the first name and its letter; a tap
  // opens the account under it, a tap elsewhere or Escape closes it
  var face = $("me-face").innerHTML;
  function corner(u) {
    var first = u ? (u.first_name ? u.first_name : u.username ? u.username : "") : "";
    if (first) {
      $("me-name").removeAttribute("data-t");
      $("me-name").textContent = first;
      $("me-face").textContent = Array.from(first)[0].toUpperCase();
    } else {
      tell($("me-name"), "me_in");
      $("me-face").innerHTML = face;
    }
  }
  function panel(open) {
    $("me-panel").hidden = !open;
    $("me-btn").setAttribute("aria-expanded", String(open));
  }
  $("me-btn").addEventListener("click", function () { panel($("me-panel").hidden); });
  document.addEventListener("click", function (e) { if (!$("me").contains(e.target)) panel(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") panel(false); });

  // presence: once signed in, this device's key is bound to the account and marks the open window every 15 s; the
  // corner's panel shows the key, the balance, the weight in the draw and the window, and sends NIKA to another key
  var net = null;
  function fmt(u) {
    var whole = u / U, frac = (u % U).toString();
    while (frac.length < 9) frac = "0" + frac;
    frac = frac.replace(/0+$/, "");
    return whole.toString() + (frac ? "." + frac : "");
  }
  function note(key) {
    if (key) tell($("net-note"), key);
    $("net-note").hidden = !key;
  }
  function shown(st) {
    if (!st.me) return;
    $("net-bal").textContent = fmt(BigInt(st.me.balance));
    $("net-w").textContent = st.me.weight;
    if (!st.n) tell($("net-here"), "me_before");
    else if (st.me.here) tell($("net-here"), "me_here", { n: st.n });
    else tell($("net-here"), "me_away");
    $("net-move").hidden = !st.n;
  }
  function present() {
    var session = localStorage.getItem(SESSION);
    if (net ? true : !session ? true : !window.nikaPresence) return;
    if (!window.crypto ? true : !crypto.subtle) { note("me_nokey"); return; }
    net = { stop: function () {} };
    window.nikaPresence.start(session, shown).then(function (h) {
      net = h;
      $("net-key").textContent = h.key;
      $("net").hidden = false;
      note(null);
    }).catch(function (e) {
      net = null;
      var m = e ? String(e.message ? e.message : e) : "";
      note(m === "account bound" ? "me_other" : (e ? e.name === "NotSupportedError" : false) ? "me_nokey" : "me_off");
    });
  }
  function absent() {
    if (net) net.stop();
    net = null;
    $("net").hidden = true;
    note(null);
  }
  $("net-copy").addEventListener("click", function () {
    var k = $("net-key").textContent;
    if (navigator.clipboard) navigator.clipboard.writeText(k).then(function () { tell($("net-copy"), "me_copied"); });
  });
  $("net-move").addEventListener("submit", function (e) {
    e.preventDefault();
    var out = $("net-out"), to = $("net-to").value.trim().toLowerCase(), amount;
    out.hidden = false;
    try {
      if (!/^[0-9a-f]{64}$/.test(to)) throw fail("me_fail", { e: say("me_to") });
      amount = units($("net-amount").value.trim().replace(",", "."));
      if (amount <= 0n) throw fail("e_balance", { b: $("net-amount").value });
    } catch (err) { out.textContent = failure(err); return; }
    window.nikaPresence.send(to, amount).then(function (r) {
      if (r.status === 200) { tell(out, "me_sent", { n: r.n }); $("net-amount").value = ""; }
      else tell(out, "me_fail", { e: r.error ? r.error : r.status });
    }).catch(function (err) { tell(out, "me_fail", { e: err.message }); });
  });

  function signedIn(r) {
    if (r.session) localStorage.setItem(SESSION, r.session);
    var u = r.user, name = [u.first_name, u.last_name].filter(Boolean).join(" ");
    corner(u);
    tell($("tg-user"), "tg_as", { name: name + (u.username ? " (@" + u.username + ")" : "") });
    $("tg-user").hidden = false;
    tell($("tg-how"), "tg_ok");
    $("tg-open").hidden = true;
    $("tg-out").hidden = inside;
    present();
  }
  function signedOut(key) {
    localStorage.removeItem(SESSION);
    absent();
    corner(null);
    $("tg-user").hidden = true;
    $("tg-out").hidden = true;
    $("tg-open").hidden = inside;
    tell($("tg-how"), key ? key : "tg_how");
  }
  function tgEvent(type) {
    var proxy = window.TelegramWebviewProxy;
    if (proxy) proxy.postEvent(type, "");
    else if (window.parent !== window) {
      window.parent.postMessage(JSON.stringify({ eventType: type, eventData: "" }), "https://web.telegram.org");
    }
  }
  function signIn() {
    var hash = new URLSearchParams(location.hash.slice(1));
    var init = hash.get("tgWebAppData"), login = hash.get("login"), session = localStorage.getItem(SESSION);
    if (init) { inside = true; tgEvent("web_app_ready"); tgEvent("web_app_expand"); }
    if (login) history.replaceState(null, "", location.pathname + location.search);
    var step = init ? api("/miniapp", { initData: init }) : login ? api("/login", { token: login })
      : session ? api("/me", { token: session }) : null;
    if (!step) return;
    tell($("tg-how"), "tg_wait");
    step.then(signedIn).catch(function () { signedOut(login ? "tg_stale" : null); });
  }

  $("form").addEventListener("submit", function (e) { e.preventDefault(); run(); });
  $("f-beta").addEventListener("input", function () { edited = true; });
  $("tg-out").addEventListener("click", function () { signedOut(); });
  apply();
  tick();
  setInterval(tick, 250);
  showLatest();
  setInterval(showLatest, 6000);
  signIn();
})();
