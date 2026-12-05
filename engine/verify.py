#!/usr/bin/env python3
"""The verifier of NIKA's timechain, one command for anyone (specification section 9): it reads the public chain of the
window service -- the files under https://nikaunicorn.one/chain/ or a folder of them -- and checks, trusting no one:
- the chain: every record re-sealed from its set by the specification's reference program (engine/core.py's Chain,
  which runs Appendix B's verify and replays the balances), hash to hash from the first window;
- the clock: the genesis and the beacon delay of the operator's file are the specification's;
- the beacon: the seed of every window is the randomness of drand quicknet's round for that window (Definition 3),
  fetched from drand and checked to be SHA-256 of the round's signature;
- the operator: every commitment and every record hash carries the operator's Ed25519 signature, every commitment
  names the record's set root and the window's round, and was made before that round;
- the transfers: every accepted move is published with its sender's signatures of the move and of its new sent total;
- the settlement: every entitlement root of roots.jsonl, the one the anchor carries to TON, is rebuilt from the chain
  and the transfers at the close of its epoch (section 8, item 7), and no epoch's root is missing.
What it cannot check from public data: that no honest heartbeat was left out of a set (the receipts that participants
hold are the proof of that, section 7), and the BLS signature of drand itself (its randomness is checked against the
round's signature, the signature against the beacon's key is left to drand's own clients).
Run: python3 -B engine/verify.py [URL or folder] [--last N]   (N: check the beacon of the last N windows only).
The testnet (https://nikaunicorn.one/test/chain/) is checked the same way; its genesis is its own, read from its file.
Exit code 0: the chain holds.
"""
import json, os, sys, tempfile, urllib.request

import nacl.exceptions
import nacl.signing

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core  # noqa: E402

PUBLIC = "https://nikaunicorn.one/chain/"
FILES = ("chain.jsonl", "sets.jsonl", "moves.jsonl", "commits.jsonl", "sigs.jsonl", "roots.jsonl", "operator.json")


def fetch(where, name):
    """A file of the public chain as text ('' when it does not exist yet)."""
    if not where.startswith("https://"):
        path = os.path.join(where, name)
        return open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    try:
        with urllib.request.urlopen(where.rstrip("/") + "/" + name, timeout=60) as f:
            return f.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return ""
        raise


def rows(text):
    return [json.loads(x) for x in text.split("\n") if x.strip()]


def main(argv):
    last = None
    if "--last" in argv:
        i = argv.index("--last")
        last = int(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    where = argv[0] if argv else PUBLIC
    texts = {name: fetch(where, name) for name in FILES}
    fails = []

    def check(name, ok):
        print(("ok   " if ok else "FAIL ") + name)
        if not ok:
            fails.append(name)

    op = json.loads(texts["operator.json"]) if texts["operator.json"] else None
    check("the operator's file is published", op is not None)
    if op is None:
        return 1
    if os.environ.get("NIKA_REHEARSAL_G"):
        core.G = int(os.environ["NIKA_REHEARSAL_G"])
    if where == PUBLIC:
        check("the main network's file says it is the main network", op.get("net", "main") == "main")
    if op.get("net") == "test":
        core.G = int(op["G"])
        core.EPOCH = int(op.get("epoch", core.EPOCH))
        print("     the testnet: its genesis %d is its own, the main network's clock starts at the specification's G" % core.G)
    else:
        check("its genesis is the specification's G (%d)" % core.G, op.get("G") == core.G)
    check("its settlement epoch is %d windows" % core.EPOCH, op.get("epoch") == core.EPOCH)
    check("its beacon delay is %d s and its beacon drand quicknet" % core.DELTA,
          op.get("delta") == core.DELTA and op.get("beacon", {}).get("chain") == core.DRAND["chain"])
    key = nacl.signing.VerifyKey(bytes.fromhex(op["key"]))

    folder = tempfile.mkdtemp(prefix="nika-verify-")
    for name in ("chain.jsonl", "sets.jsonl", "moves.jsonl"):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(texts[name])
    try:
        chain = core.Chain(os.path.join(folder, "chain.jsonl"), os.path.join(folder, "sets.jsonl"),
                           os.path.join(folder, "moves.jsonl"))
        why = ""
    except ValueError as e:
        chain, why = None, str(e)
    check("the chain re-seals by the reference program" + (": " + why if why else ""), chain is not None)
    if chain is None:
        return 1
    records = chain.records
    print("     %d windows sealed%s" % (len(records), ", the last %d" % records[-1]["n"] if records else ""))
    check("the windows run 1, 2, 3, ... with no gap", [r["n"] for r in records] == list(range(1, len(records) + 1)))

    def signed(statement, sig):
        try:
            key.verify(statement, bytes.fromhex(sig))
            return True
        except (ValueError, TypeError, nacl.exceptions.BadSignatureError):
            return False

    commits = {c["n"]: c for c in rows(texts["commits.jsonl"])}
    sigs = {s["n"]: s for s in rows(texts["sigs.jsonl"])}
    bad_c, bad_s = [], []
    for r in records:
        n, c, s = r["n"], commits.get(r["n"]), sigs.get(r["n"])
        if not (c and c["set_root"] == r["set_root"] and c["round"] == core.beacon_round(n)
                and c["t"] < core.round_time(c["round"]) and signed(core.commit_statement(n, c["set_root"]), c["sig"])):
            bad_c.append(n)
        if not (s and s["hash"] == r["hash"] and signed(core.record_statement(r["hash"]), s["sig"])):
            bad_s.append(n)
    check("every window committed and signed before its beacon round" + (" (not: %s)" % bad_c[:5] if bad_c else ""), not bad_c)
    check("every record hash signed by the operator" + (" (not: %s)" % bad_s[:5] if bad_s else ""), not bad_s)

    published = {(m["move"][0], m["move"][3]): m for m in rows(texts["moves.jsonl"])}
    bad_m = []
    for r in records:
        for m in r["moves"]:
            e = published.get((m[0], m[3]))
            sender = nacl.signing.VerifyKey(bytes.fromhex(m[0]))
            try:
                sender.verify(core.move_statement(m[1], m[2], m[3]), bytes.fromhex(e["sig"]))
                sender.verify(core.sent_statement(core.G, m[3]), bytes.fromhex(e["sentsig"]))
            except (TypeError, ValueError, nacl.exceptions.BadSignatureError):
                bad_m.append(r["n"])
    check("every accepted transfer signed by its sender: the move and its sent total" +
          (" (not: %s)" % bad_m[:5] if bad_m else ""), not bad_m)
    roots = rows(texts["roots.jsonl"])
    check("%d entitlement roots, each rebuilt from the chain at the close of its epoch" % len(roots),
          roots == chain.roots)

    shown = records if last is None else records[-last:]
    bad_b = []
    for r in shown:
        try:
            if core.beacon(core.beacon_round(r["n"])) != r["seed"]:
                bad_b.append(r["n"])
        except Exception:
            bad_b.append(r["n"])
    check("the seed of %d windows is drand's round for each" % len(shown) + (" (not: %s)" % bad_b[:5] if bad_b else ""),
          not bad_b)
    print("\n%d failed" % len(fails) if fails else "\nthe chain holds")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
