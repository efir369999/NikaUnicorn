#!/usr/bin/env python3
"""Check of the page's presence client (site/presence.js) against the window engine (engine/core.py), the owner of the
signed statements: node runs presence.js, writes the bytes of beat, move, sent and receipt statements for random inputs and
signs a beat (with its count of unicorns), a move and a sent total with a WebCrypto Ed25519 key; every byte must equal core.py's and every signature must verify
with nacl as the service verifies it. Exit code 0: the page signs what the engine checks."""
import json, os, random, subprocess, sys

import nacl.exceptions
import nacl.signing

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "engine"))
import core  # noqa: E402

NODE = r"""
const fs = require("fs");
new Function(fs.readFileSync(process.argv[1], "utf8"))();
const P = globalThis.nikaPresence, cases = JSON.parse(fs.readFileSync(0, "utf8"));
(async function () {
  const out = cases.map(function (c) { return {
    beat: P.hex(P.statements.beat(c.n, c.count)),
    move: P.hex(P.statements.move(c.to, BigInt(c.amount), BigInt(c.sent))),
    receipt: P.hex(P.statements.receipt(c.n, c.to, c.count)),
    sent: P.hex(P.statements.sent(c.g, BigInt(c.sent))),
  }; });
  const kp = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
  const pub = P.hex(await crypto.subtle.exportKey("raw", kp.publicKey));
  const c = cases[0];
  const sb = P.hex(await crypto.subtle.sign({ name: "Ed25519" }, kp.privateKey, P.statements.beat(c.n, c.count)));
  const sm = P.hex(await crypto.subtle.sign({ name: "Ed25519" }, kp.privateKey, P.statements.move(c.to, BigInt(c.amount), BigInt(c.sent))));
  const ss = P.hex(await crypto.subtle.sign({ name: "Ed25519" }, kp.privateKey, P.statements.sent(c.g, BigInt(c.sent))));
  process.stdout.write(JSON.stringify({ out: out, pub: pub, sb: sb, sm: sm, ss: ss }));
})();
"""


def main():
    rnd = random.Random(11)
    cases = [{"n": rnd.choice([1, 2, 255, 256, 525601, 6311520, rnd.randrange(1, 2**40)]),
              "to": "%064x" % rnd.randrange(2**256), "count": rnd.choice([0, 1, 13, 255, 256, 780, rnd.randrange(781)]),
              "amount": str(rnd.choice([1, 10**9, 2**53 + 1, 31536000 * 10**9, rnd.randrange(1, 2**63)])),
              "sent": str(rnd.choice([1, 2**53 + 3, 2**63 - 1, rnd.randrange(1, 2**63)])),
              "g": rnd.choice([core.G, 1796392052, rnd.randrange(2**40)])} for _ in range(500)]
    r = subprocess.run(["node", "-e", NODE, os.path.join(HERE, "presence.js")], input=json.dumps(cases),
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-1500:])
    got = json.loads(r.stdout)
    bad = 0
    for c, o in zip(cases, got["out"]):
        a, s = int(c["amount"]), int(c["sent"])
        bad += o["beat"] != core.beat_statement(c["n"], c["count"]).hex()
        bad += o["move"] != core.move_statement(c["to"], a, s).hex()
        bad += o["receipt"] != core.receipt_statement(c["n"], c["to"], c["count"]).hex()
        bad += o["sent"] != core.sent_statement(c["g"], s).hex()
    print("%d statements, %d differ" % (4 * len(cases), bad))
    c = cases[0]
    vk = nacl.signing.VerifyKey(bytes.fromhex(got["pub"]))
    try:
        vk.verify(core.beat_statement(c["n"], c["count"]), bytes.fromhex(got["sb"]))
        vk.verify(core.move_statement(c["to"], int(c["amount"]), int(c["sent"])), bytes.fromhex(got["sm"]))
        vk.verify(core.sent_statement(c["g"], int(c["sent"])), bytes.fromhex(got["ss"]))
        signed = True
    except nacl.exceptions.BadSignatureError:
        signed = False
    print("WebCrypto Ed25519 signatures verify with nacl:", signed)
    return 0 if not bad and signed else 1


if __name__ == "__main__":
    sys.exit(main())
