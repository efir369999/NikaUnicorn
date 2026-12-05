// The NIKA minter on the TON testnet, from this Mac: the anchoring wallet, the deployment and the anchor of the last
// entitlement root the window service published. Run: node ton.mjs COMMAND, one of:
//   wallet  -- makes the anchoring wallet once (its 24 words in ~/.montana/nika/anchor-testnet.json, 0600, never printed)
//              and prints its address and balance;
//   deploy  -- deploys the minter: no admin, the testnet's genesis from its operator.json, the anchoring wallet;
//   anchor  -- sends the minter the last root of roots.jsonl when it is newer than the minter's;
//   state   -- the minter's supply and roots.
// The cells are minter.mjs's, the code build.mjs's, the periods engine/core.py's through test/fixture.py.
import { readFileSync, writeFileSync, existsSync, mkdirSync, chmodSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { Cell, internal, toNano, fromNano, SendMode } from "@ton/core";
import { mnemonicNew, mnemonicToPrivateKey } from "@ton/crypto";
import { TonClient, WalletContractV5R1 } from "@ton/ton";
import { build } from "./build.mjs";
import { minterInit, anchorBody, offchain } from "./minter.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const NET = {
  rpc: "https://testnet.toncenter.com/api/v2/jsonRPC",
  chain: "https://nikaunicorn.one/test/chain/",
  content: "https://nikaunicorn.one/test/jetton.json",
  challenge: 600,          // the challenge period of the testnet, seconds (open in section 3 of the specification)
  secret: join(homedir(), ".montana", "nika", "anchor-testnet.json"),
  testOnly: true,
};
const client = new TonClient({ endpoint: NET.rpc });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function wallet() {
  if (!existsSync(NET.secret)) {
    mkdirSync(dirname(NET.secret), { recursive: true, mode: 0o700 });
    writeFileSync(NET.secret, JSON.stringify({ words: await mnemonicNew(24) }), { mode: 0o600 });
  }
  chmodSync(NET.secret, 0o600);
  const kp = await mnemonicToPrivateKey(JSON.parse(readFileSync(NET.secret, "utf-8")).words);
  const w = WalletContractV5R1.create({ workchain: 0, publicKey: kp.publicKey, walletId: { networkGlobalId: -3 } });
  return { kp, w, open: client.open(w), address: w.address.toString({ testOnly: NET.testOnly, bounceable: false }) };
}

async function fetchJson(name) {
  const r = await fetch(NET.chain + name, { cache: "no-store" });
  if (r.status === 404) return null;
  return name.endsWith(".jsonl") ? (await r.text()).split("\n").filter(Boolean).map((x) => JSON.parse(x)) : r.json();
}

async function minter(anchor) {
  const code = await build();
  const cell = (n) => Cell.fromBase64(code[n].codeBoc64);
  const op = await fetchJson("operator.json");
  const base = JSON.parse(execFileSync("python3", ["-B", join(HERE, "test", "fixture.py"), "{}"], { encoding: "utf-8" }));
  return minterInit({ code: cell("NikaMinter"), wallet: cell("JettonWallet"), record: cell("ClaimRecord"), G: op.G,
    challenge: NET.challenge, firsts: base.firsts, anchor, content: offchain(NET.content) });
}

async function send(me, to, value, body, init) {
  const seqno = await me.open.getSeqno();
  await me.open.sendTransfer({ seqno, secretKey: me.kp.secretKey, sendMode: SendMode.PAY_GAS_SEPARATELY,
    messages: [internal({ to, value, body, init, bounce: !init })] });
  for (let i = 0; i !== 30; i++) {
    await wait(3000);
    if (await me.open.getSeqno() !== seqno) return true;
  }
  return false;
}

async function roots(address) {
  const r = await client.runMethod(address, "get_roots");
  const read = (c) => { if (!c) return null; const s = c.beginParse();
    return { top: s.loadUintBig(256).toString(16).padStart(64, "0"), total: s.loadCoins(), n: s.loadUint(32), leaves: s.loadUint(32) }; };
  const inForce = read(r.stack.readCellOpt());
  const p = r.stack.readCellOpt();
  return { inForce, pending: p ? read(p.beginParse().loadRef()) : null };
}

const cmd = process.argv[2];
const me = await wallet();
if (cmd === "wallet") {
  console.log("anchoring wallet", me.address, "balance", fromNano(await client.getBalance(me.w.address)), "TON (testnet)");
} else if (["deploy", "state", "anchor"].includes(cmd)) {
  const m = await minter(me.w.address);
  const at = m.address.toString({ testOnly: NET.testOnly });
  const live = await client.isContractDeployed(m.address);
  if (cmd === "deploy" ? !live : false) {
    console.log("deploy", at, (await send(me, m.address, toNano("0.2"), undefined, m.init)) ? "sent" : "not confirmed");
  } else if (!live) {
    console.log("minter", at, "not deployed");
  } else if (cmd === "anchor") {
    const all = (await fetchJson("roots.jsonl")) ?? [];
    const last = all[all.length - 1], had = await roots(m.address);
    const newest = had.pending ?? had.inForce;
    if (!last ? true : newest ? Math.max(newest.n, last.n) === newest.n : false) {
      console.log("anchor: nothing newer than window", newest ? newest.n : "-");
    } else {
      const ok = await send(me, m.address, toNano("0.05"), anchorBody(last));
      console.log("anchor window", last.n, "total", last.total, ok ? "sent" : "not confirmed");
    }
  } else {
    const d = (await client.runMethod(m.address, "get_jetton_data")).stack;
    const big = (k, v) => typeof v === "bigint" ? v.toString() : v;
    console.log("minter", at, "supply", d.readBigNumber().toString(), JSON.stringify(await roots(m.address), big));
  }
} else {
  console.log(readFileSync(fileURLToPath(import.meta.url), "utf-8").split("\n").slice(0, 8).join("\n"));
}
