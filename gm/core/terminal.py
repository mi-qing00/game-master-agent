"""How both games print to the terminal: one style per role, word wrapping, slash commands (design review D5).

    role        look                     used for
    header      bold  ── text ──         intro, round headers, endings
    story       plain, wrapped           narration and scene text
    speech      bold name, plain words   dialogue lines, word for word
    gm          yellow (Game master) ..  clarifying questions, declines, failures: not story
    notice      magenta  » text          mechanical results (rolls, refusals)
    log         dim                      the live system log (model calls, engine verdicts)
    error       red                      refused commands and failures in the log

Every role also has a text marker (──, (Game master), », "Name:"), so nothing depends on color alone.
Color is off when output is not a terminal or NO_COLOR is set (https://no-color.org).
"""

import os
import shutil
import sys
import textwrap

MAX_WIDTH = 88
COMMANDS = ("look", "state", "help", "quit")

_CODES = {"header": "1", "name": "1", "gm": "33", "notice": "35", "log": "2", "error": "31", "agent": "36",
          "monster": "33", "ok": "32"}


def use_color() -> bool:
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def paint(text: str, role: str) -> str:
    code = _CODES.get(role, role)
    return f"\033[{code}m{text}\033[0m" if use_color() and code else text


def width() -> int:
    return min(shutil.get_terminal_size((MAX_WIDTH, 24)).columns, MAX_WIDTH)


def wrap(text: str, indent: str = "", hanging: str = "") -> str:
    """Wrap each paragraph at word boundaries to the terminal width (at most MAX_WIDTH); keeps blank lines."""
    out = []
    for paragraph in text.split("\n"):
        if not paragraph.strip():
            out.append("")
            continue
        under = hanging or indent
        if paragraph.lstrip().startswith(("- ", "• ")):
            under = indent + " " * (len(paragraph) - len(paragraph.lstrip()) + 2)  # bullets wrap under their text
        out.append(textwrap.fill(paragraph, width=width(), initial_indent=indent, subsequent_indent=under,
                                 break_long_words=False, break_on_hyphens=False))
    return "\n".join(out)


def header(text: str) -> str:
    return paint(f"── {text} ──", "header")


def story(text: str) -> str:
    return wrap(text)


def speech(who: str, what: str) -> str:
    """One dialogue line: the speaker in bold, the words wrapped under it with a hanging indent."""
    line = wrap(f"{who} {what}", hanging="    ")
    return paint(who, "name") + line[len(who):] if line.startswith(who) else line


def gm(text: str) -> str:
    return paint(wrap(f"(Game master) {text}", hanging="    "), "gm")


def notice(text: str) -> str:
    return paint(wrap(f"» {text}", indent="  ", hanging="    "), "notice")


def log(text: str, role: str = "log") -> str:
    return paint(text, role)


def slash_command(text: str) -> tuple[bool, str | None]:
    """(is a command, which one). Any line starting with "/" is a command and never reaches the game, so a typo
    such as "/stat" costs nothing (design review D2). Unknown commands come back as (True, None)."""
    if not text.startswith("/"):
        return False, None
    name = text[1:].split(maxsplit=1)[0].lower() if text[1:].strip() else ""
    return True, name if name in COMMANDS else None


UNKNOWN_COMMAND = "Unknown command. Try " + ", ".join("/" + c for c in COMMANDS) + "."
