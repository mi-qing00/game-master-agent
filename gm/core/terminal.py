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

Names (D43.6, D48). A game may register its characters' names with set_names: each is then spelled the same
way wherever it appears (model prose included: "the innkeeper" prints "the Innkeeper"), and painted in its
own color from PALETTE. Spelling is fixed before wrapping and works without color; color is laid on after
wrapping, so escape codes never count toward line width, and the line's own role color resumes after it.
"""

import os
import re
import shutil
import sys
import textwrap
from dataclasses import dataclass

MAX_WIDTH = 88
COMMANDS = ("look", "state", "help", "quit")

# The log keeps to dim and bold: hues belong to the characters (D48), so an agent's line can wear its
# character's color and nothing else in the log is mistaken for a person (D50).
_CODES = {"header": "1", "name": "1", "gm": "33", "notice": "35", "log": "2", "error": "1", "agent": "2",
          "monster": "33", "ok": "2"}

# Agents that play no character have their own hues, outside PALETTE so no world can give one to a person.
AGENT_CODES = {"interpreter": "38;5;30"}  # teal (256-color)

# The colors a world may give a character. Plain and bright ANSI hues only, so every terminal shows them.
PALETTE = {"red": "31", "green": "32", "yellow": "33", "blue": "34", "magenta": "35", "cyan": "36",
           "bright_red": "91", "bright_green": "92", "bright_yellow": "93", "bright_blue": "94",
           "bright_magenta": "95", "bright_cyan": "96"}


@dataclass(frozen=True)
class _Name:
    words: tuple[str, ...]   # the canonical spelling, word by word ("Red", "Riding", "Hood")
    code: str | None         # its PALETTE code, or None for spelling only
    pattern: re.Pattern[str]  # the name in any case, across any whitespace (a wrapped line break included)


_names: list[_Name] = []


def set_names(names: dict[str, str | None]) -> None:
    """Register the names to spell and paint: canonical spelling -> PALETTE color name (or None). Longer
    names first, so "Red Riding Hood" wins over a name inside it. Replaces any earlier registration."""
    _names.clear()
    for spelled, color in sorted(names.items(), key=lambda item: -len(item[0])):
        if color is not None and color not in PALETTE:
            raise ValueError(f"unknown color {color!r} for {spelled!r}; use one of {sorted(PALETTE)}")
        words = tuple(spelled.split())
        pattern = re.compile(r"\b" + r"\s+".join(re.escape(w) for w in words) + r"\b", re.IGNORECASE)
        _names.append(_Name(words, PALETTE[color] if color else None, pattern))


def _respell(match: re.Match[str], name: _Name) -> str:
    """The match with each word in its canonical spelling, keeping the whitespace between them."""
    gaps = re.findall(r"\s+", match.group(0))
    return "".join(word + (gaps[i] if i < len(gaps) else "") for i, word in enumerate(name.words))


def spell(text: str) -> str:
    """Every registered name in its canonical spelling."""
    for name in _names:
        text = name.pattern.sub(lambda m, n=name: _respell(m, n), text)
    return text


def _paint_names(text: str, base: str | None) -> str:
    """Each registered name in its color; the base role's color resumes after it. After wrapping only."""
    if not use_color():
        return text
    resume = f"\033[{base}m" if base else ""
    for name in _names:
        if name.code:
            text = name.pattern.sub(lambda m, n=name: f"\033[{n.code}m{m.group(0)}\033[0m{resume}", text)
    return text


def _styled(text: str, role: str | None) -> str:
    """Names painted, then the whole text in its role's color."""
    code = _CODES.get(role, role) if role else None
    return paint(_paint_names(text, code), role) if code else _paint_names(text, None)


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
    return _styled(wrap(spell(text)), None)


def speech(who: str, what: str) -> str:
    """One dialogue line: the speaker in bold, the words wrapped under it with a hanging indent."""
    who, line = spell(who), wrap(spell(f"{who} {what}"), hanging="    ")
    if not line.startswith(who):
        return _styled(line, None)
    return paint(_paint_names(who, _CODES["name"]), "name") + _styled(line[len(who):], None)


def gm(text: str) -> str:
    return _styled(wrap(spell(f"(Game master) {text}"), hanging="    "), "gm")


def notice(text: str) -> str:
    return _styled(wrap(spell(f"» {text}"), indent="  ", hanging="    "), "notice")


def log(text: str, role: str = "log") -> str:
    return paint(text, role)


def log_block(text: str, color: str | None = None, indent: str = "", hanging: str = "") -> str:
    """A log entry wrapped to the terminal, in a character's PALETTE color (an agent playing that character)
    or dim; names inside it keep their own colors (D50)."""
    code = PALETTE.get(color or "") or AGENT_CODES.get(color or "") or "log"
    return _styled(wrap(spell(text), indent=indent, hanging=hanging), code)


def slash_command(text: str) -> tuple[bool, str | None]:
    """(is a command, which one). Any line starting with "/" is a command and never reaches the game, so a typo
    such as "/stat" costs nothing (design review D2). Unknown commands come back as (True, None)."""
    if not text.startswith("/"):
        return False, None
    name = text[1:].split(maxsplit=1)[0].lower() if text[1:].strip() else ""
    return True, name if name in COMMANDS else None


UNKNOWN_COMMAND = "Unknown command. Try " + ", ".join("/" + c for c in COMMANDS) + "."
