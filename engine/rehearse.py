#!/usr/bin/env python3
"""A rehearsal of the window service on this machine against the live drand beacon: its own chain, its clock moved so
that window 1 opens now (NIKA_REHEARSAL_G), never the main chain. Three windows: two accounts get their keys from the service (one made there, one a device's old key it keeps; the
same key again for another device of the account), play and get receipts
of their counts of unicorns (7 and 5; a count above the cap of the moment and one below the accepted are refused);
window 1 is drawn between them by their weights (1 + isqrt of 7 and of 5, both 3) and sealed; its winner sends units
to the other key in window 2, signing the move and its sent total, a forged, an unsigned total and a replayed transfer
are refused; window 3 is empty and releases nothing and closes an epoch of 3 windows (NIKA_EPOCH): its entitlement root
is published and the winner's proof under it folds to it. The chain on disk is then verified by the reference program
and by verify.py.
Run: python3 -B engine/rehearse.py   (about four minutes). Exit code 0: all hold."""
import json, os, secrets, subprocess, sys, tempfile, time, urllib.request

import nacl.signing

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core  # noqa: E402

PORT = 18798
fails = []


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name, flush=True)
    if not ok:
        fails.append(name)


def call(path, body=None):
    url = "http://127.0.0.1:%d%s" % (PORT, path)
    rq = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(rq, timeout=10) as f:
            return f.status, json.load(f)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def main():
    data = tempfile.mkdtemp(prefix="nika-rehearsal-")
    g = int(time.time()) - 5
    texts = os.path.join(data, "texts.json")
    json.dump({"default": "en", "texts": {"en": {}}}, open(texts, "w"))
    env = dict(os.environ, NIKA_OPERATOR_SEED=secrets.token_hex(32), NIKA_DATA=data, NIKA_ENGINE_PORT=str(PORT),
               NIKA_REHEARSAL_G=str(g), NIKA_BOT_TOKEN="0:rehearsal", NIKA_SESSION_KEY=secrets.token_hex(32),
               NIKA_WEBHOOK_SECRET="rehearsal", NIKA_WEBHOOK="0", NIKA_TEXTS=texts,
               NIKA_SITE="https://rehearsal.invalid", NIKA_BOT="rehearsal", NIKA_EPOCH="3")
    os.environ.update(env)
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
    import auth
    log = open(os.path.join(data, "service.log"), "w")
    svc = subprocess.Popen([sys.executable, "-B", os.path.join(HERE, "service.py")], env=env, stdout=log, stderr=log)
    try:
        time.sleep(1.5)
        core.G, core.EPOCH = g, 3
        tokens = [auth.seal("session", {"id": 1000 + i, "first_name": "R%d" % i}, 3600) for i in range(3)]
        old = nacl.signing.SigningKey.generate()
        got = [call("/bind", {"token": tokens[0]}), call("/bind", {"token": tokens[1], "seed": old.encode().hex()})]
        keys = [nacl.signing.SigningKey(bytes.fromhex(r[1]["seed"])) for r in got]
        pub = [k.verify_key.encode().hex() for k in keys]
        check("two accounts get their keys: one made by the service, one a device's old key it keeps",
              all(r[0] == 200 and r[1]["key"] == p for r, p in zip(got, pub)) and pub[1] == old.verify_key.encode().hex())
        again = call("/bind", {"token": tokens[0], "seed": nacl.signing.SigningKey.generate().encode().hex()})
        check("another device of the account gets the same key", again[0] == 200 and again[1]["key"] == pub[0])
        third = call("/bind", {"token": tokens[2], "seed": old.encode().hex()})
        check("another account's key is not taken", third[0] == 200 and third[1]["key"] not in pub)
        check("a forged session is refused", call("/bind", {"token": "x.y"})[0] == 401)
        check("the keys are private to the service", oct(os.stat(os.path.join(data, "seeds.jsonl")).st_mode & 0o777) == "0o600")
        idle = nacl.signing.SigningKey(bytes.fromhex(third[1]["seed"]))
        n = core.window_at(int(time.time()))
        op = json.load(open(os.path.join(data, "pub", "operator.json")))["key"]

        def beat(i, count, m=None, signer=None):
            m = n if m is None else m
            sig = (signer or keys[i]).sign(core.beat_statement(m, count)).signature.hex()
            return call("/beat", {"key": pub[i], "n": m, "count": count, "sig": sig})

        ok = True
        for i, c in ((0, 3), (1, 5), (0, 7)):
            st, r = beat(i, c)
            nacl.signing.VerifyKey(bytes.fromhex(op)).verify(core.receipt_statement(n, pub[i], c), bytes.fromhex(r["receipt"]))
            ok = ok and st == 200 and r["count"] == c
        check("window %d: both play (7 and 5 unicorns) and hold the operator's receipts of their counts" % n, ok)
        check("a count above the cap of the moment is refused", beat(0, 780)[0] == 409)
        check("a count below the one accepted is refused", beat(0, 6)[0] == 409)
        check("a beat signed by another key is refused", beat(0, 8, signer=keys[1])[0] == 403)
        check("a beat for the next window is refused", beat(0, 8, n + 1)[0] == 409)
        st = call("/state?key=" + pub[0])[1]
        check("state: window %d, 2 present, the top 7, mine 7, weight 3, reward 60 NIKA" % n,
              st["n"] == n and st["present"] == 2 and st["top"] == 7 and st["me"]["count"] == 7
              and st["me"]["weight"] == "3" and int(st["reward"]) == core.P["R"])

        def sealed(m):
            for _ in range(60):
                s = call("/state")[1]
                if s["head"] >= m:
                    return s
                time.sleep(3)
            return call("/state")[1]

        s = sealed(1)
        win = s["last"]["winner"]
        check("window 1 sealed on the beacon: the winner is the reference draw of its counts, L 2",
              s["last"]["L"] == 2 and win in pub
              and win == core.P["draw"](s["last"]["seed"], 1, {pub[0]: 7, pub[1]: 5}))
        w = call("/windows?last=1")[1]["windows"][0]
        check("the explorer shows window 1 with its counts", w["counts"] == {pub[0]: 7, pub[1]: 5} and w["top"] == 7)
        i = pub.index(win)
        other = pub[1 - i]
        n = core.window_at(int(time.time()))
        U = core.P["U"]
        zero = call("/beat", {"key": third[1]["key"], "n": n, "count": 0,
                              "sig": idle.sign(core.beat_statement(n, 0)).signature.hex()})
        check("a key with no unicorn is present but not playing",
              zero[0] == 200 and zero[1]["present"] == 0 and call("/state")[1]["present"] == 0)

        def send(amount, sent, signer=None, told=None):
            k = signer or keys[i]
            return call("/move", {"from": win, "to": other, "amount": str(amount), "sent": str(sent),
                                  "sig": k.sign(core.move_statement(other, amount, sent)).signature.hex(),
                                  "sentsig": k.sign(core.sent_statement(g, told or sent)).signature.hex()})

        check("a transfer whose sent total is signed otherwise is refused", send(10 * U, 10 * U, told=11 * U)[0] == 403)
        check("winner sends 10 NIKA at once with a receipt", send(10 * U, 10 * U)[0] == 200)
        check("a replayed sent total is refused", send(10 * U, 10 * U)[0] == 409)
        check("a transfer signed by the recipient is refused", send(5 * U, 15 * U, keys[1 - i])[0] == 403)
        check("a transfer above the balance is refused", send(100 * U, 110 * U)[0] == 409)
        check("the balance shows the transfer at once",
              int(call("/state?key=" + win)[1]["me"]["balance"]) == 50 * U)
        s = sealed(n)
        s = sealed(n + 1)
        chain = [json.loads(x) for x in open(os.path.join(data, "pub", "chain.jsonl"))]
        sets = [json.loads(x) for x in open(os.path.join(data, "pub", "sets.jsonl"))]
        tup = [dict(r, moves=[tuple(m) for m in r["moves"]]) for r in chain]
        check("the chain on disk verifies by the reference program (%d windows)" % len(chain),
              core.P["verify"](core.FIRST, tup, sets) == "")
        bal = core.Chain(os.path.join(data, "pub", "chain.jsonl"), os.path.join(data, "pub", "sets.jsonl")).bal
        check("balances: winner 50, other 10 NIKA", bal.get(win) == 50 * U and bal.get(other) == 10 * U)
        last = chain[-1]
        check("the last window is empty and releases nothing",
              last["L"] == 0 and last["winner"] == "" and last["released"] == chain[-2]["released"])
        commits = [json.loads(x) for x in open(os.path.join(data, "pub", "commits.jsonl"))]
        op = nacl.signing.VerifyKey(bytes.fromhex(json.load(open(os.path.join(data, "pub", "operator.json")))["key"]))
        ok = True
        for c, r in zip(commits, chain):
            op.verify(core.commit_statement(c["n"], c["set_root"]), bytes.fromhex(c["sig"]))
            ok = ok and c["set_root"] == r["set_root"] and c["t"] < core.round_time(c["round"])
        check("every commitment signed, equal to its record, made before its beacon round", ok)
        roots = [json.loads(x) for x in open(os.path.join(data, "pub", "roots.jsonl"))]
        check("window 3 closes the epoch: one root, 2 leaves, total 60 NIKA, head the record of window 3",
              len(roots) == 1 and roots[0]["n"] == 3 and roots[0]["leaves"] == 2 and roots[0]["total"] == 60 * U
              and roots[0]["head"] == chain[2]["hash"])
        st, pr = call("/proof?key=" + win)
        leaf = pr.get("leaf", {})
        ok = st == 200 and leaf.get("received") == str(60 * U) and leaf.get("sent") == str(10 * U)
        if ok:
            nacl.signing.VerifyKey(bytes.fromhex(win)).verify(core.sent_statement(g, 10 * U), bytes.fromhex(leaf["sig"]))
            levels = core.ent_tree([(x["key"], int(x["received"]), int(x["sent"]), x["sig"])
                                    for x in (leaf, call("/proof?key=" + other)[1]["leaf"])])
            ok = levels[-1][0] == (bytes.fromhex(roots[0]["top"]), roots[0]["total"])
        check("the winner's proof: received 60, sent 10 NIKA, signed by its key; both leaves make the root", ok)
        v = subprocess.run([sys.executable, "-B", os.path.join(HERE, "verify.py"), os.path.join(data, "pub")],
                           capture_output=True, text=True, timeout=120)
        print(v.stdout, end="")
        check("verify.py holds the rehearsal chain: transfers signed, the root rebuilt", v.returncode == 0)
    finally:
        svc.terminate()
        log.close()
        print("data:", data)
    print("\n%d failed" % len(fails) if fails else "\nall hold")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
