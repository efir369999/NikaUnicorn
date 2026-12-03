# Nika Unicorn (NIKA)

A memecoin on TON about time. The whole issue is 31 536 000 NIKA, one per second of a year, minted once. Every 60 seconds the reward of the window goes, whole, to one participant of that window, drawn by the public randomness beacon drand; the chance grows with the wallet. Every draw can be checked by anyone.

Site: https://nikaunicorn.one -- Telegram: [@nikaunicornbot](https://t.me/nikaunicornbot)

## Inside

- [NIKA_Specification_v2.1.md](NIKA_Specification_v2.1.md) -- the specification, owner of every rule and number; its reference program is Appendix B.
- [check_spec.py](check_spec.py) -- runs the reference program and confirms every number and vector of the text.
- [site/](site/) -- the site nikaunicorn.one, which is also the Mini App of @nikaunicornbot: one page; opened in Telegram it greets the participant.
  - `build.py` reads the numbers from the specification and builds the page into `site/dist/static`;
  - `check_draw.py` compares the draw of the page (`draw.js`) with the reference program.
- [.github/workflows/pages.yml](.github/workflows/pages.yml) -- on every push: both checks, the build, publication to GitHub Pages.

## Run

    python3 -B check_spec.py
    python3 -B site/check_draw.py      # needs node
    python3 -B site/build.py

This is a specification, not a running system. NIKA has no price; nothing here is investment advice.
