#!/usr/bin/env python3
"""The off-chain side of the minter tests: everything the contracts must agree with is computed here by its owner,
engine/core.py and the reference program of the specification, and never repeated in JavaScript.

Input (argv[1], JSON): {"leaves": [[i, received, sent], ...], "badsent": [i], "minter": hex, "claims": [[i, payto hex]],
"absent": [i], "schedule": [n]}. Key i is the Ed25519 key of seed SHA-256("nika-test-i").
Output (JSON): G, firsts, top, total, count, the proofs of the leaves by i, claim signatures by i, absence proofs by i
(the neighbours of key i in this tree), and C(n) for the windows asked."""
import hashlib, json, os, sys
from operator import gt, lt
import nacl.signing

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
import core  # noqa: E402

ZERO = "00" * 64


def signer(i):
    return nacl.signing.SigningKey(hashlib.sha256(b"nika-test-%d" % i).digest())


def key(i):
    return signer(i).verify_key.encode().hex()


def proof(levels, leaves, j):
    k, received, sent, sig = leaves[j]
    return {"key": k, "received": received, "sent": sent, "sig": sig, "index": j,
            "path": [[h.hex(), s] for h, s in core.ent_path(levels, j)]}


def main(q):
    out = {"G": core.G, "firsts": core.FIRST, "W": core.W}
    rows = []
    for i, received, sent in q.get("leaves", []):
        sig = ZERO
        if sent:
            told = sent + 1 if i in q.get("badsent", []) else sent
            sig = signer(i).sign(core.sent_statement(core.G, told)).signature.hex()
        rows.append((key(i), received, sent, sig))
    if rows:
        leaves = sorted(rows)
        levels = core.ent_tree(leaves)
        top, total = levels[-1][0]
        out.update(top=top.hex(), total=total, count=len(leaves))
        index = {k: j for j, (k, *_) in enumerate(leaves)}
        out["proofs"] = {str(i): proof(levels, leaves, index[key(i)]) for i, *_ in q["leaves"]}
        out["claims"] = {}
        for i, pay_to in q.get("claims", []):
            _, received, sent, _ = leaves[index[key(i)]]
            st = core.claim_statement(q["minter"], pay_to, received - sent)
            out["claims"][str(i)] = signer(i).sign(st).signature.hex()
        out["absent"] = {}
        for i in q.get("absent", []):
            k = key(i)
            left = [j for j, row in enumerate(leaves) if lt(row[0], k)]
            right = [j for j, row in enumerate(leaves) if gt(row[0], k)]
            out["absent"][str(i)] = {"key": k,
                                     "left": proof(levels, leaves, left[-1]) if left else None,
                                     "right": proof(levels, leaves, right[0]) if right else None}
    out["keys"] = {str(i): key(i) for i in q.get("keysOf", [])}
    out["schedule"] = {str(n): sum(core.P["reward"](m, core.FIRST) for m in range(1, n + 1)) for n in q.get("schedule", [])}
    return out


if __name__ == "__main__":
    print(json.dumps(main(json.loads(sys.argv[1]))))
