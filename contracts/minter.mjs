// The cells of the NIKA minter, one owner for the tests, the deployment and the anchor (article 8): its initial data and
// the bodies of Anchor, Claim and Challenge, as contracts/tolk/messages.tolk and storage.tolk lay them out. A root is
// read in the form engine/core.py settle() publishes in roots.jsonl: n, top, total, leaves, head.
import { beginCell, contractAddress } from "@ton/core";

export const OP = { anchor: 0x4e4b0001, challenge: 0x4e4b0002, claim: 0x4e4b0003 };

const big = (h) => BigInt("0x" + h);

// the path of a leaf from the leaf up, one Sibling cell per level that has one
const sibling = (path, i) => i in path ?
  beginCell().storeUint(big(path[i][0]), 256).storeUint(BigInt(path[i][1]), 64).storeMaybeRef(sibling(path, i + 1)).endCell() : null;

// a LeafProof: (key, received, sent, sig), its index and its path; amounts may come as numbers or decimal strings
export const leafCell = (p) => beginCell().storeUint(big(p.key), 256).storeUint(BigInt(p.received), 64)
  .storeUint(BigInt(p.sent), 64).storeBuffer(Buffer.from(p.sig, "hex")).storeUint(p.index, 32)
  .storeMaybeRef(sibling(p.path, 0)).endCell();

// TEP-64 off-chain metadata: the prefix 0x01 and the URL of the JSON
export const offchain = (url) => beginCell().storeUint(1, 8).storeStringTail(url).endCell();

// the minter's code and initial data: supply 0, nothing minted, no root, the anchoring address, and what never changes
export function minterInit({ code, wallet, record, G, challenge, firsts, anchor, content }) {
  const f = beginCell();
  for (const x of firsts) f.storeUint(x, 24);
  const fixed = beginCell().storeUint(G, 32).storeUint(challenge, 32).storeRef(f.endCell())
    .storeRef(content ?? beginCell().endCell()).storeRef(wallet).storeRef(record).endCell();
  const data = beginCell().storeCoins(0).storeCoins(0).storeAddress(anchor).storeMaybeRef(null).storeMaybeRef(null)
    .storeRef(fixed).endCell();
  const init = { code, data };
  return { init, address: contractAddress(0, init) };
}

export const anchorBody = (root, queryId = 0) => beginCell().storeUint(OP.anchor, 32).storeUint(queryId, 64)
  .storeUint(big(root.top), 256).storeUint(BigInt(root.total), 64).storeUint(root.n, 32).storeUint(root.leaves, 32)
  .storeUint(big(root.head), 256).endCell();

export const claimBody = (proof, payTo, sig, queryId = 0) => beginCell().storeUint(OP.claim, 32).storeUint(queryId, 64)
  .storeRef(leafCell(proof)).storeAddress(payTo).storeBuffer(Buffer.from(sig, "hex")).endCell();

export const challengeBody = (old, present, absent, queryId = 0) => beginCell().storeUint(OP.challenge, 32)
  .storeUint(queryId, 64).storeMaybeRef(old ? leafCell(old) : null).storeMaybeRef(present ? leafCell(present) : null)
  .storeMaybeRef(absent ? beginCell().storeMaybeRef(absent.left ? leafCell(absent.left) : null)
    .storeMaybeRef(absent.right ? leafCell(absent.right) : null).endCell() : null).endCell();
