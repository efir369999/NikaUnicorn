// The head of nikaunicorn.one, after the Pantheon on Fire of Montana's app (Montana-TG Web/site/app/wallet.js and app.css):
// the name with its flame, the coin -- the unicorn on its face, Montana's pyramid on its back, as the app's coin has it --
// that catches fire at the taps and spins at their speed (the count itself is not shown), a small coin rising where
// a finger lands, embers while it burns, and the coins rising at both edges as every window closes (window.nikaRise, called
// by app.js at the close). The taps mint nothing: NIKA are issued only by the window's draw (rule 0); the fire is the coin's.
"use strict";
(function () {
  var LIMIT = 13;      // taps counted in one second, as the Pantheon counts them (MTPantheon)
  var QUIET = 3000;    // the fire goes out three quiet seconds after the last tap or the last finger's lift
  var TURN = 1.4;      // one turn per 1.4 s for each tap of the last second (MTCoinDial)
  var STRETCH = 28;    // every 28 points of a finger's way over the coin is one more tap (MTCoinTapPad)
  var RISEN = 5;       // small coins rising at once, at most
  var EMBERS = 36;     // embers in the air, at most
  var COLORS = ["#ffd60a", "#ffb340", "#ff9f0a", "#ff6a00"];
  function byId(id) { return document.getElementById(id); }
  var pad = byId("pad"), coin = byId("coin"), glow = byId("glow"), ring = byId("ring"), flame = byId("flame"),
      hint = byId("hint"), embers = byId("embers"), sides = byId("sides");
  if (!pad) return;
  function still() { return matchMedia("(prefers-reduced-motion: reduce)").matches; }

  var taps = [], speed = 0, lit = false, going = 0, settling = 0, sparking = 0, hintTurn = 0;
  var turned = 0, last = null, raf = 0, turn = null;
  var fingers = {}, held = 0;

  // the coin: it spins at the taps' speed, and with no tap in the last second it finishes its turn and stands on its face
  function put(a) { coin.style.transform = "rotateY(" + a + "deg)"; }
  function frame(now) {
    var dt = last === null ? 0 : Math.min(0.1, Math.max(0, (now - last) / 1000));
    last = now;
    var v = Math.max(speed, 1);
    var next = turned + dt * v * 360 / TURN;
    if (speed === 0 && next >= 360) { turned = 0; put(0); raf = 0; last = null; return; }
    turned = next % 360;
    put(turned);
    raf = requestAnimationFrame(frame);
  }
  function spin() { if (!raf && !still()) { turn && turn.cancel(); last = null; raf = requestAnimationFrame(frame); } }
  // at rest the coin makes one whole turn as it comes back; with Reduce Motion its turn is a light
  function turnOnce() {
    if (turn) turn.cancel();
    if (raf) return;
    put(0);
    turn = still()
      ? coin.animate([{ opacity: 0.35 }, { opacity: 1 }], { duration: 600, easing: "ease-out" })
      : coin.animate([{ transform: "rotateY(0deg)" }, { transform: "rotateY(360deg)" }], { duration: 1100, easing: "ease-in-out" });
  }

  function draw() {
    flame.classList.toggle("lit", lit);
    ring.classList.toggle("on", lit);
    glow.classList.toggle("on", lit);
    glow.style.opacity = lit ? (speed > 0 ? Math.min(0.95, 0.4 + speed * 0.045) : 0.3) : 0;
  }

  // the fire: lit by a touch, it burns while a finger holds the coin and goes out three quiet seconds after
  function light() {
    if (!lit) { lit = true; sparks(); }
    clearTimeout(going);
    draw();
  }
  function goOut() {
    clearTimeout(going);
    going = setTimeout(function () {
      lit = false; speed = 0; taps = [];
      clearInterval(sparking); sparking = 0;
      draw();
      if (!raf) turnOnce();
    }, QUIET);
  }
  function settle() {
    clearInterval(settling);
    settling = setInterval(function () {
      var now = Date.now();
      taps = taps.filter(function (t) { return now - t < 1000; });
      if (speed !== taps.length) { speed = taps.length; draw(); }
      if (!taps.length) clearInterval(settling);
    }, 100);
  }
  function haptic() {
    var proxy = window.TelegramWebviewProxy;
    if (proxy) proxy.postEvent("web_app_trigger_haptic_feedback", JSON.stringify({ type: "impact", impact_style: "light" }));
  }
  function tap(x, y) {
    var now = Date.now();
    taps = taps.filter(function (t) { return now - t < 1000; });
    light();
    if (!held) goOut();
    if (taps.length >= LIMIT) return;
    taps.push(now);
    speed = taps.length;
    haptic();
    rise(x, y);
    spin();
    settle();
    draw();
  }

  // a small coin of ours rising where the finger landed, turning once as it goes
  function small(side) {
    var k = document.createElement("span");
    k.className = "coin turn";
    k.style.width = k.style.height = side + "px";
    [["front", "/icon.png"], ["back", "/coin-back.jpg"]].forEach(function (f) {
      var i = document.createElement("img");
      i.className = f[0]; i.src = f[1]; i.alt = "";
      k.appendChild(i);
    });
    return k;
  }
  function rise(x, y) {
    var r = pad.getBoundingClientRect(), pop = document.createElement("span");
    pop.className = "pop" + (still() ? " still" : "");
    pop.style.left = (x - r.left) + "px";
    pop.style.top = (y - r.top) + "px";
    pop.appendChild(small(22));
    pad.appendChild(pop);
    setTimeout(function () { pop.remove(); }, 850);
    var all = pad.querySelectorAll(".pop");
    for (var i = 0; i < all.length - RISEN; i++) all[i].remove();
  }

  // embers: while the coin burns they leave its rim and rise, the more the faster it is tapped
  function ember() {
    if (still() || embers.childElementCount >= EMBERS) return;
    var e = document.createElement("i"), a = Math.random() * Math.PI, size = 3 + Math.random() * 4;
    e.className = "ember";
    e.style.left = (50 + Math.cos(a) * 44) + "%";
    e.style.top = (50 + Math.sin(a) * 30) + "%";
    e.style.width = e.style.height = size + "px";
    e.style.background = COLORS[Math.floor(Math.random() * COLORS.length)];
    e.style.setProperty("--dx", Math.round((Math.random() - 0.5) * 70) + "px");
    e.style.setProperty("--dy", Math.round(-90 - Math.random() * 90) + "px");
    e.style.animationDuration = (1.1 + Math.random() * 0.8).toFixed(2) + "s";
    e.addEventListener("animationend", function () { e.remove(); });
    embers.appendChild(e);
  }
  function sparks() {
    clearInterval(sparking);
    var beat = 0;
    sparking = setInterval(function () {
      beat++;
      if (speed > 0 || beat % 3 === 0) ember();
      if (speed > 6) ember();
    }, 90);
  }

  // the window closed: our coin rises at both edges with the window's reward, turns once and fades
  window.nikaRise = function () {
    if (!sides) return;
    var cs = sides.querySelectorAll(".coin");
    for (var i = 0; i < cs.length; i++) { cs[i].classList.remove("turn"); void cs[i].offsetWidth; cs[i].classList.add("turn"); }
    sides.className = "sides" + (still() ? " still" : "");
    void sides.offsetWidth;
    sides.classList.add("go");
  };

  // the coin and a little past its rim takes every finger; its corners do not
  function inside(x, y) {
    var r = pad.getBoundingClientRect();
    return Math.hypot(x - (r.left + r.width / 2), y - (r.top + r.height / 2)) <= r.width / 2;
  }
  function showHint() { hintTurn++; hint.classList.add("on"); hint.removeAttribute("aria-hidden"); }
  function hideHintSoon() {
    var t = ++hintTurn;
    setTimeout(function () { if (t === hintTurn) { hint.classList.remove("on"); hint.setAttribute("aria-hidden", "true"); } }, QUIET);
  }
  pad.addEventListener("pointerdown", function (e) {
    e.preventDefault();
    if (!inside(e.clientX, e.clientY)) return;
    try { pad.setPointerCapture(e.pointerId); } catch (x) { }
    fingers[e.pointerId] = { x: e.clientX, y: e.clientY, path: 0 };
    held++;
    showHint();
    tap(e.clientX, e.clientY);
  });
  pad.addEventListener("pointermove", function (e) {
    var f = fingers[e.pointerId];
    if (!f) return;
    f.path += Math.hypot(e.clientX - f.x, e.clientY - f.y);
    f.x = e.clientX; f.y = e.clientY;
    while (STRETCH <= f.path) { f.path -= STRETCH; tap(f.x, f.y); }
  });
  function up(e) {
    if (!fingers[e.pointerId]) return;
    delete fingers[e.pointerId];
    held = Math.max(0, held - 1);
    if (!held) { goOut(); hideHintSoon(); }
  }
  pad.addEventListener("pointerup", up);
  pad.addEventListener("pointercancel", up);
  pad.addEventListener("keydown", function (e) {
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    var r = coin.getBoundingClientRect();
    tap(r.left + r.width / 2, r.top + r.height / 2);
  });
  draw();
  turnOnce();   // the page opens with the coin's one whole turn, as the Pantheon's does
})();
