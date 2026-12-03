# Nika Unicorn (NIKA)

A memecoin on TON about time. The issue is capped at 31 536 000 NIKA, one per second of a year, and none of it is minted in advance: the reward of every window is issued by the rules in its own window -- no reserve, no admin key, nothing to trust. Every 60 seconds the reward of the window goes, whole, to one participant of that window, drawn by the public randomness beacon drand; the chance grows with the wallet. Every draw can be checked by anyone.

Site: https://nikaunicorn.one -- Telegram: [@nikaunicornbot](https://t.me/nikaunicornbot)

## Inside

- [NIKA_Specification_v2.1.md](NIKA_Specification_v2.1.md) -- the specification, owner of every rule and number; its reference program is Appendix B.
- [check_spec.py](check_spec.py) -- runs the reference program and confirms every number and vector of the text.
- [site/](site/) -- the site nikaunicorn.one, which is also the Mini App of @nikaunicornbot: one page in English, Russian and Chinese (the system's language; `?lang=` to choose).
  - `texts.json` -- every phrase of the page and of the bot, in the three languages;
  - `build.py` -- reads the numbers from the specification and builds the page into `site/dist/static` (the language button and the palette are Montana's: [montana_messenger](https://github.com/efir369999/montana_messenger));
  - `check_draw.py` -- compares the draw of the page (`draw.js`) with the reference program.
- [server/auth.py](server/auth.py) -- sign-in through the bot: checks Telegram's signature (the Mini App's launch data, or the bot's ten-minute link) and gives a signed session; nothing is stored.
- [.github/workflows/checks.yml](.github/workflows/checks.yml) -- the checks on every push.

## Run

    python3 -B check_spec.py
    python3 -B site/check_draw.py      # needs node

This is a specification, not a running system. NIKA has no price; nothing here is investment advice.
