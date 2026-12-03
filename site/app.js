// The page of nikaunicorn.one: the clock of the window, the drand beacon and the draw anyone can check.
// The numbers come from the specification through #params (site/build.py); the draw is nikaDraw of draw.js.
"use strict";
(function () {
  var P = JSON.parse(document.getElementById("params").textContent);
  var U = BigInt(P.U);
  var BEACON = "https://api.drand.sh/" + P.drand.chain + "/public/";
  var edited = false, lastMinute = -1;

  function $(id) { return document.getElementById(id); }
  function pad(x) { return (x < 10 ? "0" : "") + x; }
  function hhmm(sec) { var d = new Date(sec * 1000); return pad(d.getUTCHours()) + ":" + pad(d.getUTCMinutes()); }
  function span(ms) {
    var m = Math.floor(ms / 60000), d = Math.floor(m / 1440), h = Math.floor(m % 1440 / 60);
    return d + " д " + h + " ч " + (m % 60) + " мин";
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  // the clock: a window is one UTC minute
  function tick() {
    var now = Date.now() / 1000, s = Math.floor(now), open = s - s % P.W;
    $("utc").textContent = hhmm(open) + " UTC";
    $("left").textContent = P.W - (s - open);
    $("bar").style.width = ((now - open) / P.W * 100).toFixed(2) + "%";
    if (open !== lastMinute) {
      if (lastMinute >= 0) closed(lastMinute, open);
      lastMinute = open;
    }
    var g = Date.parse(P.genesis) - Date.now();
    $("to-genesis").textContent = g > 0 ? span(g) : "наступил";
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
    fetch(BEACON + "latest", { cache: "no-store" }).then(function (x) { return x.json(); }).then(function (j) {
      $("round").textContent = j.round;
      $("beta").textContent = j.randomness.slice(0, 16) + "…";
      if (!$("f-beta").value) { $("f-beta").value = j.randomness; run(); }
    }).catch(function () { $("round").textContent = "нет связи с маяком"; });
  }
  function closed(open, close) {
    var r = roundAt(close), wait = Math.max(0, (roundTime(r) + 1.5) * 1000 - Date.now());
    setTimeout(function () {
      fetchRound(r).then(function (j) {
        $("closed").textContent = hhmm(open) + " UTC → раунд " + j.round + ", β " + j.randomness.slice(0, 16) + "…";
        if (!edited) { $("f-beta").value = j.randomness; run(); }
      }).catch(function () { $("closed").textContent = hhmm(open) + " UTC → раунд " + r + " ещё не получен"; });
    }, wait);
  }

  // the draw anyone can check
  function units(text) {
    if (!/^\d+(\.\d{1,9})?$/.test(text)) throw new Error("баланс «" + text + "» — число NIKA, до 9 знаков после точки");
    var p = text.split(".");
    return BigInt(p[0]) * U + BigInt(((p[1] ? p[1] : "") + "000000000").slice(0, 9));
  }
  function members(text) {
    var m = new Map();
    text.split("\n").forEach(function (line) {
      var t = line.trim().split(/\s+/);
      if (!t[0]) return;
      if (m.has(t[0])) throw new Error("участник «" + t[0] + "» назван дважды");
      m.set(t[0], units(t.length > 1 ? t[1].replace(",", ".") : "0"));
    });
    return m;
  }
  function percent(w, total) { return (Number(w * 1000000n / total) / 10000).toFixed(2) + " %"; }
  function run() {
    var out = $("result");
    out.hidden = false;
    out.textContent = "";
    var set, n;
    try {
      set = members($("f-set").value);
      n = $("f-n").value.trim();
      if (!/^\d+$/.test(n)) throw new Error("n — целое число");
      if (!set.size) throw new Error("пустое окно: победителя нет, банк переносится в следующее");
    } catch (e) { out.appendChild(el("p", "err", e.message)); return; }
    nikaDraw($("f-beta").value, n, set, U).then(function (r) {
      out.appendChild(el("p", "win", "Победитель: " + r.winner));
      out.appendChild(el("p", "small", "x = " + r.x + " из суммы весов " + r.total));
      var t = el("table"), head = el("tr");
      ["Участник", "Вес", "Шанс"].forEach(function (h) { head.appendChild(el("th", "", h)); });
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
    }).catch(function (e) { out.appendChild(el("p", "err", e.message)); });
  }

  // Telegram: opened as the Mini App of the bot, the page gets its launch data in the hash of its address
  // (tgWebAppData) and reads it itself, without a third-party script. The name shown is what the client sent; the
  // check of its signature (HMAC by the token of the bot) needs a server and is the next step.
  function tgEvent(type) {
    var proxy = window.TelegramWebviewProxy;
    if (proxy) proxy.postEvent(type, "");
    else if (window.parent !== window) {
      window.parent.postMessage(JSON.stringify({ eventType: type, eventData: "" }), "https://web.telegram.org");
    }
  }
  function telegram() {
    var data = new URLSearchParams(location.hash.slice(1)).get("tgWebAppData"), user = null;
    if (!data) return;
    tgEvent("web_app_ready");
    tgEvent("web_app_expand");
    try { user = JSON.parse(new URLSearchParams(data).get("user")); } catch (e) { user = null; }
    if (!user) return;
    var name = [user.first_name, user.last_name].filter(Boolean).join(" ");
    $("tg-user").textContent = "Привет, " + name + (user.username ? " (@" + user.username + ")" : "") + "!";
    $("tg-user").hidden = false;
    $("tg-how").textContent = "Nika Unicorn открыта в Telegram. Участие в окне откроется со стартом сети.";
    $("tg-open").hidden = true;
    var card = $("tg");
    card.parentNode.insertBefore(card, $("window"));  // in Telegram the greeting comes first
  }

  $("form").addEventListener("submit", function (e) { e.preventDefault(); run(); });
  $("f-beta").addEventListener("input", function () { edited = true; });
  telegram();
  tick();
  setInterval(tick, 250);
  showLatest();
  setInterval(showLatest, 6000);
})();
