// The draw of a window, Definition 3 of NIKA_Specification_v2.1 (Appendix B, function draw):
// members sorted and distinct, weight w(b) = 1 + floor(b / 1 NIKA), x = SHA-256(beta ‖ n as 8 bytes) mod total weight.
"use strict";

function hexToBytes(hex) {
  const clean = hex.trim().toLowerCase();
  if (!/^[0-9a-f]+$/.test(clean) || clean.length % 2) throw new Error("beta")  // app.js names it in the page's language;
  const out = new Uint8Array(clean.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(clean.substr(2 * i, 2), 16);
  return out;
}

function nikaWeight(units, U) {
  return 1n + units / U;
}

async function nikaDraw(seedHex, n, balances, U) {
  // balances: Map id -> units (BigInt); returns {winner, x, total, rows}
  const keys = Array.from(balances.keys()).sort();
  if (!keys.length) return { winner: "", x: 0n, total: 0n, rows: [] };
  const seed = hexToBytes(seedHex);
  const buf = new Uint8Array(seed.length + 8);
  buf.set(seed, 0);
  let m = BigInt(n);
  for (let i = 7; i >= 0; i--) { buf[seed.length + i] = Number(m % 256n); m = m / 256n; }
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", buf));
  let x = 0n;
  for (const b of digest) x = x * 256n + BigInt(b);
  const rows = keys.map(function (k) { return { id: k, weight: nikaWeight(balances.get(k), U) }; });
  const total = rows.reduce(function (s, r) { return s + r.weight; }, 0n);
  x = x % total;
  let left = x, winner = "";
  for (const r of rows) {
    left -= r.weight;
    if (left < 0n) { winner = r.id; break; }
  }
  return { winner: winner, x: x, total: total, rows: rows };
}

if (typeof module !== "undefined") module.exports = { nikaDraw: nikaDraw, hexToBytes: hexToBytes };
