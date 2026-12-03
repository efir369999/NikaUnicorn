#!/usr/bin/env python3
"""The specification of NIKA as code: the one reader of NIKA_Specification_v2.1.md (article 8).

The specification owns the rule. Its reference program (Appendix B) is run from the text itself, and its genesis G and
revision are read from the text; check_spec.py, the site's build and the window engine all take them from here and
repeat nothing.
"""
import os, re

SPEC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "NIKA_Specification_v2.1.md")
# the beacon of the draw, drand quicknet [DRAND]: chain hash, genesis time and period, as drand publishes them in /info
DRAND = {"chain": "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971", "genesis": 1692803367, "period": 3,
         "scheme": "bls-unchained-g1-rfc9380",
         "public_key": "83cf0f2896adee7eb8b5f01fcad3912212c437e0073e911fb90022d3e760183c8c4b450b6a0a6c3ac6a5776a2d1064510d1f"
                       "ec758c921cc22b0e17e63aaf4bcb5ed66304de9cf809bd274ca73bab4af5a6e9c76a4bc09e76eae8991ef5ece45a"}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def text():
    return open(SPEC, encoding="utf-8").read()


def section(lines, head, stop):
    a = lines.index(head)
    return lines[a + 2:lines.index(stop, a)]


def reference():
    """The reference program of Appendix B, run: its names (U, S, R, W, MONTHS, periods, reward, draw, step, seal,
    run, verify, ...)."""
    body = section(text().split("\n"), "Appendix B. The reference program", "Appendix C. Glossary")
    prog = "\n".join(l[4:] for l in body if l.startswith("    ") or not l)
    ns = {}
    exec(compile(prog, "Appendix B", "exec"), ns)
    return ns


def genesis():
    """The genesis G of the parameter table (the clock of the main network starts): (year, month)."""
    m = re.search(r"Genesis time G 00:00 UTC, 1 (\w+) (\d{4})", " ".join(text().split()))
    return int(m.group(2)), MONTHS.index(m.group(1)) + 1


def revision():
    return re.search(r"revision (\d+\.\d+)", " ".join(text().split())).group(1)
