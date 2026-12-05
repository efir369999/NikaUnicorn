// The page of nikaunicorn.one, a tap game (the words 180 and 203 of the author): three views over a tab bar at the bottom.
// The game fills the screen -- the reward of the window over its coins, its leader and those playing, the count of
// unicorns, the coin to tap and the window's clock; the wallet -- the sign-in, the balance, the key and the transfers;
// the info -- the rules, the halving, the drand beacon, the explorer of sealed windows and the draw anyone can check. In
// Telegram the Mini App takes the full screen and its back button returns to the game. Its words are in the chosen language; the sign-in is through the bot. The numbers and the words come in #params (site/build.py); the language is
// Montana's switcher's (MT_pickLang, and MT_setLang here says the page again); the draw is nikaDraw of draw.js; the
// sign-in is the service under /api (server/auth.py), and its corner, top left, is the person's own; the coin's fire and
// the coins rising as a window closes are fire.js (window.nikaRise); presence in the windows, the balance and transfers
// are presence.js (window.nikaPresence) against the window service (engine/service.py), and so is the explorer of the
// sealed windows, whose every draw the form re-runs. The service is the testnet's until the main network's clock starts
// (#params nets, site/build.py NETS), then the main network's.
"use strict";
(function () {
  var P = JSON.parse(document.getElementById("params").textContent);
  if (elsewhere(P.regions)) return;
  var U = BigInt(P.U);
  var BEACON = "https://api.drand.sh/" + P.drand.chain + "/public/";
  var SESSION = "nika.session";
  var T = words(window.MT_pickLang ? window.MT_pickLang() : "en");
  var NET = Date.now() < Date.parse(P.genesis) ? P.nets.test : P.nets.main, TEST = NET === P.nets.test;
  var edited = false, lastMinute = -1, inside = false, expect = null, reward = null, playing = false, before = 0;

  // the entry (the word 281 of the author): a browser on build.HOST goes on to the site of its region by the clock zone
  // of its device, its path, query and hash kept; the Mini App stays where Telegram opened it
  function elsewhere(R) {
    var tg = window.Telegram && window.Telegram.WebApp && window.Telegram.WebApp.initData;
    if (location.hostname !== R.entry || tg || window.TelegramWebviewProxy || location.hash.indexOf("tgWebApp") !== -1) return false;
    var zone = "";
    try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) { zone = ""; }
    var to = R.zones.some(function (z) { return zone.indexOf(z) === 0; }) ? R.americas : R.rest;
    if (to === location.hostname) return false;
    location.replace("https://" + to + location.pathname + location.search + location.hash);
    return true;
  }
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
        setTimeout(windows, 9000);
        var won = document.querySelectorAll(".won");
        for (var i = 0; i < won.length; i++) won[i].textContent = reward === null ? say("n_reward") : whole(reward);
        if (window.nikaRise) window.nikaRise();
      }
      lastMinute = open;
    }
    mine();
    var g = Math.floor((Date.parse(P.genesis) - Date.now()) / 60000);
    if (g > 0) tell($("to-genesis"), "h_span", { d: Math.floor(g / 1440), h: Math.floor(g % 1440 / 60), m: g % 60 });
    else tell($("to-genesis"), "h_came");
  }

  // the game: the unicorns of this device in the open window (presence.js counts them), the hint while it has none, and
  // the window as the service sees it -- its leading count, those playing and its reward by the specification's
  // schedule, over the coins as their badge
  function whole(u) { var x = fmt(u), i = x.indexOf("."); return i < 0 ? x : x.slice(0, i + 3); }
  function mine() {
    var c = window.nikaPresence ? window.nikaPresence.count() : 0;
    $("mine").textContent = String(c);
    $("hint").classList.toggle("on", !c);
  }
  function game(st) {
    if (!st) { $("top").textContent = "—"; $("here").textContent = "—"; return; }
    var c = window.nikaPresence ? window.nikaPresence.count() : 0;
    $("top").textContent = String(st.n ? Math.max(st.top, playing ? c : 0) : 0);
    $("here").textContent = String(st.present);
    if (typeof st.accounts === "number") $("accounts").textContent = String(st.accounts);
    if (st.reward) { reward = BigInt(st.reward); $("reward").removeAttribute("data-t"); $("reward").textContent = whole(reward); }
    before = st.n ? 0 : st.G - st.now;
    prompt();
    shown(st);
  }
  function prompt() {
    var e = $("play");
    if (before > 0) {
      var m = Math.ceil(before / 60);
      tell(e, "g_before", { d: Math.floor(m / 1440), h: Math.floor(m % 1440 / 60), m: m % 60 });
    } else if (!playing) tell(e, "g_sign");
    e.hidden = before <= 0 && playing;
  }
  // the last sealed window, said under the clock: who took its reward with how many unicorns, or that it released nothing
  function last(w) {
    var e = $("last"), mineWon = !!(net && w.winner === net.key);
    var args = { time: hhmm(w.close - P.W), nika: whole(BigInt(w.reward)), u: w.winner ? w.counts[w.winner] : 0 };
    if (!w.winner) tell(e, "g_empty", args);
    else if (mineWon) tell(e, "g_won", args);
    else tell(e, "g_lost", Object.assign(args, { id: w.winner.slice(0, 8) + "…" }));
    e.classList.toggle("you", mineWon);
    e.hidden = false;
  }
  // the views: one shown at a time; the tab of the shown one is selected, and in Telegram any view but the game shows
  // the host's back button, which returns to it
  var VIEWS = ["game", "wallet", "info"], bridge = null, back = null;
  function view(name) {
    VIEWS.forEach(function (v) {
      $("v-" + v).hidden = v !== name;
      $("t-" + v).setAttribute("aria-selected", String(v === name));
    });
    $("v-" + name).scrollTop = 0;
    var b = bridge ? (bridge.isVersionAtLeast ? bridge.isVersionAtLeast("6.1") : false) : false;
    if (b) {
      if (!back) { back = function () { view("game"); }; bridge.BackButton.onClick(back); }
      if (name === "game") bridge.BackButton.hide(); else bridge.BackButton.show();
      bridge.HapticFeedback.selectionChanged();
    }
  }
  VIEWS.forEach(function (v) { $("t-" + v).addEventListener("click", function () { view(v); }); });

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
  // a count of unicorns in the form: a whole number from 0 to the cap of a window, T W
  function count(text) {
    var cap = P.TAPS * P.W, c = /^\d{1,4}$/.test(text) ? Number(text) : -1;
    if (Math.min(c, cap - c) < 0) throw fail("e_count", { b: text, cap: cap });
    return c;
  }
  function members(text) {
    var m = new Map();
    text.split("\n").forEach(function (line) {
      var t = line.trim().split(/\s+/);
      if (!t[0]) return;
      if (m.has(t[0])) throw fail("e_twice", { id: t[0] });
      m.set(t[0], count(t.length > 1 ? t[1] : "0"));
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
    nikaDraw($("f-beta").value, n, set).then(function (r) {
      if (!r.winner) { out.appendChild(el("p", "err", say("e_empty"))); return; }
      out.appendChild(el("p", "win", say("v_win", { id: r.winner })));
      if (expect !== null) out.appendChild(el("p", "small", expect === r.winner ? say("v_same") : say("v_diff", { id: expect })));
      out.appendChild(el("p", "small", say("v_x", { x: r.x, t: r.total })));
      var t = el("table"), head = el("tr");
      ["v_who", "c_top", "v_weight", "v_chance"].forEach(function (h) { head.appendChild(el("th", "", say(h))); });
      t.appendChild(head);
      r.rows.forEach(function (row) {
        var tr = el("tr");
        tr.appendChild(el("td", "", row.id));
        tr.appendChild(el("td", "", String(row.count)));
        tr.appendChild(el("td", "", String(row.weight)));
        tr.appendChild(el("td", "", percent(row.weight, r.total)));
        t.appendChild(tr);
      });
      var box = el("div", "scroll");
      box.appendChild(t);
      out.appendChild(box);
    }).catch(function (e) { out.appendChild(el("p", "err", failure(e))); });
  }

  // the explorer: the last sealed windows of the service; the number of a window puts its beacon value, its number and
  // the counts of its members into the form, and the draw there must name the record's winner
  function windows() {
    fetch(NET.api + "/windows?last=10", { cache: "no-store" }).then(function (x) {
      if (!x.ok) throw new Error(String(x.status));
      return x.json();
    }).then(function (j) {
      var rows = $("c-rows"), me = net ? net.key : "";
      rows.textContent = "";
      if (j.windows.length) last(j.windows[0]);
      j.windows.forEach(function (w) {
        var tr = el("tr"), first = el("td"), who = el("td", w.winner && w.winner === me ? "you" : "");
        if (w.L) {
          var b = el("button", "mini", String(w.n));
          b.type = "button";
          b.addEventListener("click", function () { check(w); });
          first.appendChild(b);
        } else first.textContent = String(w.n);
        tr.appendChild(first);
        tr.appendChild(el("td", "", hhmm(w.close - P.W)));
        tr.appendChild(el("td", "", String(w.L)));
        tr.appendChild(el("td", "", String(w.top)));
        if (!w.winner) tell(who, "c_carried");
        else if (w.winner === me) tell(who, "c_you");
        else { who.textContent = w.winner.slice(0, 8) + "…"; who.title = w.winner; }
        tr.appendChild(who);
        tr.appendChild(el("td", "", w.winner ? fmt(BigInt(w.reward)) : "0"));
        rows.appendChild(tr);
      });
      $("c-box").hidden = !j.windows.length;
      if (!j.windows.length) tell($("c-none"), TEST ? "c_soon" : "c_none");
      $("c-none").hidden = !!j.windows.length;
    }).catch(function () {
      tell($("c-none"), "me_off");
      $("c-none").hidden = false;
      $("c-box").hidden = true;
    });
  }
  function check(w) {
    $("f-beta").value = w.seed;
    $("f-n").value = String(w.n);
    $("f-set").value = Object.keys(w.counts).sort().map(function (k) { return k + " " + w.counts[k]; }).join("\n");
    edited = true;
    expect = w.winner;
    run();
    view("info");
    $("verify").scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function network() {
    var url = location.origin + NET.chain;
    $("c-file").href = NET.chain + "chain.jsonl";
    tell($("c-note"), "c_note", { url: TEST ? " " + url : "" });
    $("c-net").hidden = !TEST;
    $("me-net").hidden = !TEST;
    if (window.nikaPresence) window.nikaPresence.use(NET.api);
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
  // opens the wallet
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
  $("me-btn").addEventListener("click", function () { view("wallet"); });
  // the bot sends the way in back to the address it came from, one of build.SITES (a mirror reads the same engine)
  $("tg-open").href += "-" + location.hostname.replace(/\./g, "_");

  // presence: once signed in, this device's key is bound to the account and marks the open window every 15 s; the
  // wallet shows the key, the balance, the weight in the draw and the window, and sends NIKA to another key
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
  // the balance shows in the corner over the game too (the word 213: the NIKA of the testnet seen as they come), and
  // lights up when it grows
  var held = null, sealed = -1;
  function shown(st) {
    if (!st.me) return;
    var bal = BigInt(st.me.balance), chip = $("me-bal");
    $("net-bal").textContent = fmt(bal);
    chip.textContent = whole(bal) + " NIKA";
    chip.hidden = false;
    if (held !== null && bal > held) { chip.classList.remove("up"); void chip.offsetWidth; chip.classList.add("up"); }
    if (held === null || bal !== held || st.head !== sealed) history();
    held = bal;
    sealed = st.head;
    $("net-w").textContent = st.me.weight;
    if (!st.n) tell($("net-here"), "me_before");
    else if (st.me.here) tell($("net-here"), "me_here", { n: st.n });
    else tell($("net-here"), "me_away");
    $("w-send").disabled = !st.n;
    if (!st.n) unfold(null);
  }
  // Send and Receive: each unfolds its card under the pair and folds the other; Receive draws the key's code once, with
  // Montana's qr.js (laid beside the page by site/build.py)
  function unfold(card) {
    [["w-send", "net-move"], ["w-recv", "w-recv-card"]].forEach(function (p) {
      var on = p[1] === card;
      $(p[1]).hidden = !on;
      $(p[0]).setAttribute("aria-expanded", String(on));
    });
    if (card === "w-recv-card" && net && net.key && !$("w-qr").firstChild) {
      import("/qr.js").then(function (m) { if (!$("w-qr").firstChild) $("w-qr").appendChild(m.qrCode(net.key, 200, "M")); });
    }
  }
  $("w-send").addEventListener("click", function () { unfold($("net-move").hidden ? "net-move" : null); });
  $("w-recv").addEventListener("click", function () { unfold($("w-recv-card").hidden ? "w-recv-card" : null); });
  // the history: the movements of this key, newest first -- a window won, NIKA from a key, NIKA to a key; a transfer not
  // yet sealed shows as waiting; and its unicorns (the word 360): their total and the windows it played, each with its
  // count and whether it won. All of it is read again when the balance moves or the service seals a window (its head)
  var ARROW = { received: "M12 5v14M6 13l6 6 6-6", sent: "M12 19V5M6 11l6-6 6 6" };
  function coin() { var ic = el("span", "ic"), img = el("img"); img.src = "/icon.png"; img.alt = ""; ic.appendChild(img); return ic; }
  // one line of a list in the wallet: its sign, its words over its time, and its amount on the right
  function line(list, ic, lw, cap, ld) {
    var li = el("li"), lt = el("span", "lt");
    lt.appendChild(lw);
    lt.appendChild(cap);
    li.appendChild(ic);
    li.appendChild(lt);
    li.appendChild(ld);
    list.appendChild(li);
    return li;
  }
  function history() {
    if (!net || !net.key) return;
    fetch(NET.api + "/history?last=30&key=" + net.key, { cache: "no-store" }).then(function (x) {
      if (!x.ok) throw new Error(String(x.status));
      return x.json();
    }).then(function (j) {
      var list = $("w-hist"), plays = $("w-played");
      list.textContent = "";
      j.items.forEach(function (it) {
        var ic = el("span", "ic"), lw = el("span", "lw"), cap = el("span", "cap"), plus = it.kind !== "sent";
        if (it.kind === "won") { ic = coin(); tell(lw, "h_won", { n: it.n }); }
        else {
          ic.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + ARROW[it.kind] + '"/></svg>';
          tell(lw, it.kind === "sent" ? "h_out" : "h_in", { id: it.peer.slice(0, 8) + "…" });
          lw.title = it.peer;
        }
        if (it.sealed) cap.textContent = hhmm(it.close - P.W) + " UTC";
        else tell(cap, "h_wait");
        var li = line(list, ic, lw, cap, el("b", "ld" + (plus ? " plus" : ""), (plus ? "+" : "−") + whole(BigInt(it.amount))));
        if (!it.sealed) li.className = "wait";
      });
      $("w-none").hidden = !!j.items.length;
      $("net-u").textContent = String(j.unicorns);
      plays.textContent = "";
      j.played.forEach(function (p) {
        var lw = el("span", "lw");
        tell(lw, p.won ? "p_won" : "p_win", { n: p.n });
        line(plays, coin(), lw, el("span", "cap", hhmm(p.close - P.W) + " UTC"), el("b", "ld" + (p.won ? " plus" : ""), String(p.count)));
      });
      $("w-unplayed").hidden = !!j.played.length;
    }).catch(function () {});
  }
  function present() {
    var session = localStorage.getItem(SESSION);
    if (net ? true : !session ? true : !window.nikaPresence) return;
    if (!window.crypto ? true : !crypto.subtle) { note("me_nokey"); return; }
    net = { stop: function () {} };
    window.nikaPresence.start(session, game).then(function (h) {
      net = h;
      playing = true;
      prompt();
      $("net-key").textContent = h.key;
      $("net").hidden = false;
      note(null);
    }).catch(function (e) {
      net = null;
      note((e ? e.name === "NotSupportedError" : false) ? "me_nokey" : "me_off");
    });
  }
  function absent() {
    if (net) net.stop();
    net = null;
    playing = false;
    prompt();
    $("net").hidden = true;
    $("me-bal").hidden = true;
    held = null;
    sealed = -1;
    unfold(null);
    $("w-qr").textContent = "";
    $("w-hist").textContent = "";
    $("w-played").textContent = "";
    $("net-u").textContent = "—";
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
      if (r.status === 200) { tell(out, "me_sent", { n: r.n }); $("net-amount").value = ""; history(); }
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
  // the Mini App takes the whole screen (the word 180 of the author), its bars black, a drag down the coin no close; the
  // close and menu of the host float over the top and the page keeps clear of them by its safe area (style.css --top)
  function host(b) {
    bridge = b;
    document.documentElement.classList.add("tg");
    if (!bridge || !bridge.initData) { tgEvent("web_app_ready"); tgEvent("web_app_expand"); return; }
    function at(v) { return bridge.isVersionAtLeast ? bridge.isVersionAtLeast(v) : false; }
    bridge.ready();
    bridge.expand();
    if (at("6.1")) { bridge.setHeaderColor("#000000"); bridge.setBackgroundColor("#000000"); }
    if (at("7.7")) bridge.disableVerticalSwipes();
    if (at("8.0")) bridge.requestFullscreen();
    if (at("7.8")) $("story").hidden = false;
  }
  function signIn() {
    var hash = new URLSearchParams(location.hash.slice(1));
    var tg = window.Telegram ? window.Telegram.WebApp : null;
    var init = hash.get("tgWebAppData") || (tg ? tg.initData : ""), login = hash.get("login");
    var session = localStorage.getItem(SESSION);
    if (init) { inside = true; host(tg); }
    if (login) window.history.replaceState(null, "", location.pathname + location.search);
    var step = init ? api("/miniapp", { initData: init }) : login ? api("/login", { token: login })
      : session ? api("/me", { token: session }) : null;
    if (!step) return;
    tell($("tg-how"), "tg_wait");
    step.then(signedIn).catch(function () { signedOut(login ? "tg_stale" : null); });
  }

  $("form").addEventListener("submit", function (e) { e.preventDefault(); run(); });
  ["f-beta", "f-n", "f-set"].forEach(function (id) {
    $(id).addEventListener("input", function () { edited = true; expect = null; });
  });
  $("tg-out").addEventListener("click", function () { signedOut(); });
  // the coin's people (the words 311-316): friends are offered the bot with the invitation; in the Mini App the story
  // carries the picture of the coin (build.py story) and the bot's address in its text
  var BOT = "https://t.me/" + P.bot;
  $("invite").addEventListener("click", function () {
    var link = "https://t.me/share/url?url=" + encodeURIComponent(BOT) + "&text=" + encodeURIComponent(say("share_text"));
    if (bridge ? bridge.openTelegramLink : false) bridge.openTelegramLink(link);
    else window.open(link, "_blank", "noopener");
  });
  $("story").addEventListener("click", function () {
    if (bridge ? bridge.shareToStory : false) bridge.shareToStory(location.origin + "/story.jpg", { text: say("story_text") + " " + BOT });
  });
  network();
  apply();
  tick();
  setInterval(tick, 250);
  showLatest();
  setInterval(showLatest, 6000);
  windows();
  if (window.nikaPresence) { window.nikaPresence.onCount(mine); window.nikaPresence.look(game); }
  prompt();
  signIn();
})();
