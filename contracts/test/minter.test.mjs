// The minter of NIKA in @ton/sandbox against its off-chain owner: the tree, the proofs, the signatures and C(n) come from
// engine/core.py through test/fixture.py, so a disagreement between the contract and the specification fails here.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { Blockchain } from "@ton/sandbox";
import { beginCell, Cell, contractAddress, toNano } from "@ton/core";
import { build } from "../build.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const fixture = (q) => JSON.parse(execFileSync("python3", ["-B", join(HERE, "fixture.py"), JSON.stringify(q)], { encoding: "utf-8" }));
const hex = (a) => a.hash.toString("hex");
const CHALLENGE = 3600;
const U = 1000000000n; // one NIKA in units

const sibling = (path, i) => i >= path.length ? null :
  beginCell().storeUint(BigInt("0x" + path[i][0]), 256).storeUint(path[i][1], 64).storeMaybeRef(sibling(path, i + 1)).endCell();
const leafCell = (p, over = {}) => {
  const l = { ...p, ...over };
  return beginCell().storeUint(BigInt("0x" + l.key), 256).storeUint(l.received, 64).storeUint(l.sent, 64)
    .storeBuffer(Buffer.from(l.sig, "hex")).storeUint(l.index, 32).storeMaybeRef(sibling(l.path, 0)).endCell();
};

async function setup() {
  const code = await build();
  const cell = (n) => Cell.fromBase64(code[n].codeBoc64);
  const base = fixture({ schedule: [1, 2, 172800, 172801, 172802] });
  const chain = await Blockchain.create();
  chain.now = base.G + 1000 * base.W;
  const anchor = await chain.treasury("anchor");
  const user = await chain.treasury("user");
  const firsts = beginCell();
  for (const f of base.firsts) firsts.storeUint(f, 24);
  const fixed = beginCell().storeUint(base.G, 32).storeUint(CHALLENGE, 32).storeRef(firsts.endCell())
    .storeRef(beginCell().endCell()).storeRef(cell("JettonWallet")).storeRef(cell("ClaimRecord")).endCell();
  const data = beginCell().storeCoins(0).storeCoins(0).storeAddress(anchor.address).storeMaybeRef(null).storeMaybeRef(null)
    .storeRef(fixed).endCell();
  const init = { code: cell("NikaMinter"), data };
  const minter = contractAddress(0, init);
  await anchor.send({ to: minter, value: toNano("1"), init, bounce: false });
  const get = async (method, args = []) => (await chain.runGetMethod(minter, method, args)).stackReader;
  // the exit code of the first transaction on the address, or of the minter
  const exit = (res, addr = minter) => {
    const tx = res.transactions.find((t) => t.inMessage?.info.dest?.equals?.(addr));
    return tx.description.computePhase.type === "vm" ? tx.description.computePhase.exitCode : "skipped";
  };
  const send = (from, body, value = toNano("0.2")) => from.send({ to: minter, value, body });
  const anchorMsg = (f, window, over = {}) => beginCell().storeUint(0x4e4b0001, 32).storeUint(0, 64)
    .storeUint(BigInt("0x" + f.top), 256).storeUint(over.total ?? f.total, 64).storeUint(window, 32).storeUint(f.count, 32)
    .storeUint(0, 256).endCell();
  const claimMsg = (proof, payTo, sig, over = {}) => beginCell().storeUint(0x4e4b0003, 32).storeUint(0, 64)
    .storeRef(leafCell(proof, over)).storeAddress(payTo).storeBuffer(Buffer.from(sig, "hex")).endCell();
  const challengeMsg = (old, present, absent) => beginCell().storeUint(0x4e4b0002, 32).storeUint(0, 64)
    .storeMaybeRef(old ? leafCell(old) : null).storeMaybeRef(present ? leafCell(present) : null)
    .storeMaybeRef(absent ? beginCell().storeMaybeRef(absent.left ? leafCell(absent.left) : null)
      .storeMaybeRef(absent.right ? leafCell(absent.right) : null).endCell() : null).endCell();
  const balance = async (owner) => {
    const w = (await get("get_wallet_address", [{ type: "slice", cell: beginCell().storeAddress(owner).endCell() }])).readAddress();
    const acc = await chain.getContract(w);
    if (acc.accountState?.type !== "active") return 0n;
    return (await chain.runGetMethod(w, "get_wallet_data", [])).stackReader.readBigNumber();
  };
  const supply = async () => (await get("get_jetton_data")).readBigNumber();
  const pending = async () => { const r = await get("get_roots"); r.readCellOpt(); return r.readCellOpt(); };
  const later = () => { chain.now += CHALLENGE + 1; };
  return { chain, anchor, user, minter, base, get, exit, send, anchorMsg, claimMsg, challengeMsg, balance, supply, pending, later };
}

test("the minter: deployment, anchors, claims, challenges and the cap", async (t) => {
  const s = await setup();
  const M = hex(s.minter), P = hex(s.user.address);

  await t.test("deployed with supply 0, no admin, C(n) of the specification", async () => {
    const d = await s.get("get_jetton_data");
    assert.equal(d.readBigNumber(), 0n);
    assert.equal(d.readBoolean(), true);
    assert.equal(d.readAddressOpt(), null);
    for (const [n, c] of Object.entries(s.base.schedule))
      assert.equal((await s.get("get_schedule", [{ type: "int", value: BigInt(n) }])).readBigNumber(), BigInt(c), "C(" + n + ")");
  });

  // root 1: key 1 won 100 NIKA, key 2 won 50
  const r1 = fixture({ leaves: [[1, 100n * U + "", 0], [2, 50n * U + "", 0]].map(([i, r, x]) => [i, Number(r), x]), minter: M,
    claims: [[1, P], [2, P]] });

  await t.test("an anchor is refused from another address, ahead of time and above the schedule", async () => {
    assert.equal(s.exit(await s.send(s.user, s.anchorMsg(r1, 900))), 401);
    assert.equal(s.exit(await s.send(s.anchor, s.anchorMsg(r1, 1001))), 402);
    const c = BigInt(fixture({ schedule: [3] }).schedule["3"]);
    assert.equal(s.exit(await s.send(s.anchor, s.anchorMsg(r1, 3, { total: c + 1n }))), 403);
  });

  await t.test("root 1 waits for its challenge period; a claim before it is refused; a sound root is not refused", async () => {
    assert.equal(s.exit(await s.send(s.anchor, s.anchorMsg(r1, 900))), 0);
    assert.notEqual(await s.pending(), null);
    assert.equal(s.exit(await s.send(s.anchor, s.anchorMsg(r1, 901))), 405);
    assert.equal(s.exit(await s.send(s.user, s.claimMsg(r1.proofs["1"], s.user.address, r1.claims["1"]))), 407);
    assert.equal(s.exit(await s.send(s.user, s.challengeMsg(null, r1.proofs["1"], null))), 410);
    s.later();
  });

  await t.test("a claim mints received - sent to the address its key named, once", async () => {
    assert.equal(s.exit(await s.send(s.user, s.claimMsg(r1.proofs["1"], s.user.address, r1.claims["1"]), toNano("0.05"))), 413);
    assert.equal(s.exit(await s.send(s.user, s.claimMsg(r1.proofs["1"], s.user.address, r1.claims["2"]))), 409);
    assert.equal(s.exit(await s.send(s.user, s.claimMsg(r1.proofs["1"], s.user.address, r1.claims["1"], { received: 200 * 1e9 }))), 408);
    assert.equal(s.exit(await s.send(s.user, s.claimMsg(r1.proofs["1"], s.user.address, r1.claims["1"]))), 0);
    assert.equal(await s.balance(s.user.address), 100n * U);
    assert.equal(await s.supply(), 100n * U);
    await s.send(s.user, s.claimMsg(r1.proofs["1"], s.user.address, r1.claims["1"]));
    assert.equal(await s.supply(), 100n * U, "a second claim pays nothing");
    assert.equal((await s.get("get_minted")).readBigNumber(), 100n * U);
  });

  await t.test("a root that takes back what a key received is refused by challenge", async () => {
    const r2 = fixture({ leaves: [[1, 90e9, 0], [2, 60e9, 0]], minter: M });
    assert.equal(s.exit(await s.send(s.anchor, s.anchorMsg(r2, 950, { total: 140e9 }))), 404);
    assert.equal(s.exit(await s.send(s.anchor, s.anchorMsg(r2, 899))), 404);
    assert.equal(s.exit(await s.send(s.anchor, s.anchorMsg(r2, 950))), 0);
    assert.equal(s.exit(await s.send(s.user, s.challengeMsg(r1.proofs["1"], r2.proofs["1"], null))), 0);
    assert.equal(await s.pending(), null);
  });

  await t.test("a root that spends for a key more than it signed is refused by challenge", async () => {
    const r3 = fixture({ leaves: [[1, 100e9, 10e9], [2, 50e9, 0], [3, 10e9, 0]], badsent: [1], minter: M });
    assert.equal(s.exit(await s.send(s.anchor, s.anchorMsg(r3, 951))), 0);
    assert.equal(s.exit(await s.send(s.user, s.challengeMsg(null, r3.proofs["1"], null))), 0);
    assert.equal(await s.pending(), null);
  });

  await t.test("a root that drops a key is refused by its absence between two neighbours", async () => {
    const r4 = fixture({ leaves: [[2, 50e9, 0], [3, 100e9, 0], [4, 10e9, 0]], absent: [1], minter: M });
    assert.equal(s.exit(await s.send(s.anchor, s.anchorMsg(r4, 952))), 0);
    assert.equal(s.exit(await s.send(s.user, s.challengeMsg(r1.proofs["1"], null, r4.absent["1"]))), 0);
    assert.equal(await s.pending(), null);
  });

  await t.test("the cap: no mint takes the total minted above the T of the root in force", async () => {
    // key 1 sent its 100 to key 3 in a chat after claiming them; T stays 150, and key 3's claim would mint past it
    const r5 = fixture({ leaves: [[1, 100e9, 100e9], [2, 50e9, 0], [3, 100e9, 0]], minter: M, claims: [[2, P], [3, P]] });
    assert.equal(s.exit(await s.send(s.anchor, s.anchorMsg(r5, 960))), 0);
    s.later();
    const res = await s.send(s.user, s.claimMsg(r5.proofs["3"], s.user.address, r5.claims["3"]));
    assert.equal(s.exit(res), 0);
    assert.equal(await s.supply(), 100n * U, "the mint past the cap is refused");
    const record = (await s.get("get_record_address", [{ type: "int", value: BigInt("0x" + r5.proofs["3"].key) }])).readAddress();
    assert.equal((await s.chain.runGetMethod(record, "get_claimed", [])).stackReader.readBigNumber(), 0n, "the record is rolled back");
    assert.equal(s.exit(await s.send(s.user, s.claimMsg(r5.proofs["2"], s.user.address, r5.claims["2"]))), 0);
    assert.equal(await s.supply(), 150n * U, "up to the cap it mints");
  });
});
