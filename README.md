# Nika Unicorn (NIKA)

A memecoin on TON about time. The issue is capped at 31 536 000 NIKA, one per second of a year, and none of it is minted in advance: the reward of every window is issued by the rules in its own window -- no reserve, no admin key, nothing to trust. Every 60 seconds is a game in the Mini App: the reward of the window goes, whole, to whoever collected the most unicorns in it -- taps of the coin, under the cap of a second in the specification's table; an equal count is drawn by the public randomness beacon drand, the chance growing with the wallet. Every window can be checked by anyone.

Site: https://nikaunicorn.one -- Telegram: [@nikaunicornbot](https://t.me/nikaunicornbot)

## Inside

- [NIKA_Specification_v2.1.md](NIKA_Specification_v2.1.md) -- the specification, owner of every rule and number; its reference program is Appendix B.
- [spec.py](spec.py) -- the one reader of the specification: runs its reference program from the text, reads its genesis G and the beacon.
- [check_spec.py](check_spec.py) -- runs the reference program and confirms every number and vector of the text.
- [engine/](engine/) -- the window engine: `core.py` (the calendar of windows, the drand round of every draw, the timechain sealed by the reference program), `service.py` (presence keys, heartbeats carrying the count of unicorns under the cap, with signed receipts of the count, transfers, the commitment before the beacon, the seal of every window), `check_core.py` and `rehearse.py` (a live rehearsal of three windows on drand), `verify.py` (the verifier of the public chain, one command for anyone).
- [site/](site/) -- the site nikaunicorn.one, which is also the Mini App of @nikaunicornbot: a tap game on one page in English, Russian and Chinese (the system's language; `?lang=` to choose) -- three tabs at the bottom: Play (the coin, the count of unicorns, the reward, the leader and the clock of the window, on one screen), Wallet (sign-in, balance, key, transfers), Info (rules, halving, the explorer of sealed windows and the draw anyone can check).
  - `texts.json` -- every phrase of the page and of the bot, in the three languages;
  - `build.py` -- reads the numbers from the specification and builds the page into `site/dist/static` (the language button and the palette are Montana's: [montana_messenger](https://github.com/efir369999/montana_messenger));
  - `check_draw.py` -- compares the draw of the page (`draw.js`) with the reference program.
  - `presence.js` -- the presence key of the device (Ed25519, WebCrypto), its count of unicorns in the window, its heartbeat and transfers; `check_presence.py` compares its signed bytes with the engine's.
- [server/auth.py](server/auth.py) -- sign-in through the bot: checks Telegram's signature (the Mini App's launch data, or the bot's ten-minute link) and gives a signed session; nothing is stored.
- [.github/workflows/checks.yml](.github/workflows/checks.yml) -- the checks on every push.

## Run

    python3 -B check_spec.py
    python3 -B engine/check_core.py --live
    python3 -B site/check_draw.py      # needs node
    python3 -B site/check_presence.py  # needs node and pynacl

Verify the public chain of the windows:

    python3 -B engine/verify.py https://nikaunicorn.one/chain/

The testnet runs now (https://nikaunicorn.one/test/chain/); the main network's clock starts at 00:00 UTC on 1 January 2027. NIKA has no price; nothing here is investment advice.
