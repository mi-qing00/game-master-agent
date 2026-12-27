"""Schemas for a social world (format "social"): typed handles, commands as data, facts, rules.

A social world is a set of characters on a grid who talk, give, inspect and act through commands
declared in the world file. Nothing about a particular world lives in code: Python only provides
the primitives (requirements, effects, detectors) that the data combines. See
the Blood Moon brief (C1 to C4, archived) and docs/decisions.md (D2).
"""

import re
from enum import StrEnum
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from gm.core.schema import Pos, StrictModel
from gm.engine.models.enums import Terrain

# The colors a world may give a character's name (D48). Each front end renders them its own way.
CHARACTER_COLORS = ("red", "green", "yellow", "blue", "magenta", "cyan", "bright_red", "bright_green",
                    "bright_yellow", "bright_blue", "bright_magenta", "bright_cyan")

SOCIAL_FORMAT = "social"
# 2: the chronicle replaces character memory and carried turns (D44); 3: no stored conversations (D45);
# 4: the latest refused message has its own slot (D64)
SOCIAL_SCHEMA_VERSION = 4
"""A place every character can walk to: its own starting tile."""


class HandleType(StrEnum):
    """What a command parameter accepts. A wrong type is refused with `wrong_target_type`."""

    CHARACTER = "character"
    ITEM = "item"
    FIXTURE = "fixture"
    FACT = "fact"
    DIRECTION = "direction"
    AREA = "area"
    PLACE = "place"          # a character, fixture or area: somewhere to walk to
    INSPECTABLE = "inspectable"  # a character, fixture or item
    AUDIENCE = "audience"    # one or more characters, or "everyone" in the area
    TEXT = "text"            # free words (what is said aloud)
    VOLUME = "volume"        # whisper, talk or shout (D45)


class FactKind(StrEnum):
    FACT = "fact"
    LIE = "lie"
    ACCUSATION = "accusation"


class Manner(StrEnum):
    """Objective tone of an action, tagged by the interpreter (player) or the NPC itself."""

    CALM = "calm"
    FRIENDLY = "friendly"
    EVASIVE = "evasive"
    THREATENING = "threatening"
    VIOLENT = "violent"


class Volume(StrEnum):
    """How loudly a line is spoken; with distance, it decides who hears it (D45)."""

    WHISPER = "whisper"
    TALK = "talk"
    SHOUT = "shout"


class Earshot(StrictModel):
    """How far one volume carries (D45). Tiles are counted as steps, diagonals included (D41)."""

    tiles: int | None = Field(ge=0, description="Heard word for word within this many tiles in the same room; "
                                          "null: the whole room.")
    addressed_only: bool = Field(default=False, description=(
        "Only the people addressed hear the words (a whisper), however close anyone else stands."))
    seen_by_watchful: str | None = Field(default=None, description=(
        "What a watchful person in the room who does not hear the words perceives, with {speaker} and "
        "{addressed}; null: nothing."))
    other_rooms: str | None = Field(default=None, description=(
        "What everyone in the other rooms perceives, with {speaker} and {area}; null: nothing."))


def default_hearing() -> dict[Volume, Earshot]:
    return {
        Volume.WHISPER: Earshot(tiles=1, addressed_only=True, seen_by_watchful="{speaker} whispers to {addressed}."),
        Volume.TALK: Earshot(tiles=3, seen_by_watchful="{speaker} talks quietly with {addressed}."),
        Volume.SHOUT: Earshot(tiles=None, other_rooms="Someone shouts in the {area}."),
    }


class Detector(StrEnum):
    EVENT = "event"
    CONTRADICTION = "contradiction"
    CLUE = "clue"
    MANNER = "manner"
    JUDGMENT = "judgment"


class EndingType(StrEnum):
    GOOD = "good"
    MIXED = "mixed"  # the night is survived at a price (D42)
    BAD = "bad"


Node = dict[str, Any]
"""A requirement or effect: {"op": <primitive name>, ...arguments}. Arguments may name a command
parameter as "$param", or "actor" / "target". Checked against the primitive registry at load."""


class Area(StrictModel):
    x: tuple[int, int] = Field(description="Inclusive columns.")
    y: tuple[int, int] = Field(description="Inclusive rows.")
    description: str = Field(default="", description="What the room looks like, for the opening scene and /look.")

    def contains(self, pos: Pos) -> bool:
        return self.x[0] <= pos[0] <= self.x[1] and self.y[0] <= pos[1] <= self.y[1]


class ItemDef(StrictModel):
    description: str
    inspect: str = ""
    use_hint: str = ""
    tags: list[str] = Field(default_factory=list)
    holder: str = Field(description="Who holds it at the start: a character, or a fixture it lies at (D40). "
                        "Items are always held by someone or something.")
    visible: bool = Field(default=True, description="Others in the room can see the holder has it.")
    seen_as: str = Field(default="", description="How it looks to others when visible, e.g. \"a bottle in her "
                                                 "basket\". Says nothing of what it does.")
    called: list[str] = Field(default_factory=list, description=(
        "Words that name it in a line or a gesture, e.g. [\"coins\", \"purse\"]; the last word of its id always "
        "counts (\"silver_bullet\": \"bullet\"). Used to catch a gesture handing over an item (D46)."))


class FixtureDef(StrictModel):
    pos: Pos = Field(description="A floor tile, or a wall tile beside the floor for something set into a wall "
                                 "(a door, a window). Either way it belongs to the room it opens onto.")
    description: str
    name: str = Field(default="", description="Short name for where people are, e.g. \"the fireplace\".")
    inspect: str = ""
    state: str | None = None
    reveals: list[str] = Field(default_factory=list, description="Facts revealed to whoever inspects it.")
    on_arrive: list[Node] = Field(default_factory=list, description=(
        "Effects run for whoever walks to this fixture (D40); guard them with `cases`. The stairs give a paying "
        "guest what lies in her room, with no room on the map."))


class FactDef(StrictModel):
    kind: FactKind
    text: str
    about: str | None = Field(default=None, description="For accusations: the accused character.")
    exposed_by: list[str] = Field(
        default_factory=list, description="Lies: exposed when the witness believes ALL of these (D4).")
    supported_by: list[str] = Field(default_factory=list, description="Accusations: facts that back them.")
    leak_words: list[list[str]] = Field(
        default_factory=list,
        description="For the leak check: a sentence holding every word of one group states this fact.")
    said_with: list[str] = Field(
        default_factory=list,
        description="Optional (D39): a quote claiming this fact must hold one of these words (word starts: "
        "'heal' matches 'heals'). Never shown to a model. Set it only where no paraphrase can do without.")


class CommandDef(StrictModel):
    """One command any character may have on its menu. `name` is the verb shown to models; two
    commands may share a name (the hunter's and the rope's `detain`) but never sit on one menu."""

    name: str
    description: str
    params: dict[str, HandleType] = Field(default_factory=dict)
    optional: list[str] = Field(default_factory=list, description=(
        "Params that may be left out; the effect decides what an absent one means (talk's volume, D45)."))
    requires: list[Node] = Field(default_factory=list)
    effects: list[Node] = Field(default_factory=list)
    manner: Manner | None = Field(default=None, description="Manner this command always carries (detain: violent).")
    aimed: str | None = Field(default=None, description="Parameter naming who the action is aimed at.")
    broadcast: bool = Field(default=True, description="Watchful characters in the area see it happen.")
    describe: str = Field(default="", description="How it looks, e.g. '{actor} gives the {item} to {target}'.")
    reply: bool = Field(default=False, description="The aimed-at NPC gets an addressed reply turn (give, detain).")
    heard_afar: str = Field(default="", description="What everyone in the other rooms hears when it happens, "
                            "e.g. 'A gunshot cracks from the {area}.' Empty: it is not heard beyond the room.")

    @model_validator(mode="after")
    def _optional_are_params(self) -> "CommandDef":
        unknown = [p for p in self.optional if p not in self.params]
        if unknown:
            raise ValueError(f"command {self.name}: optional {unknown} are not among its params {list(self.params)}")
        return self


class EventMatch(StrictModel):
    """Which perceived command an `event` detector or rule reacts to. Unset fields match anything."""

    command: list[str] = Field(default_factory=list, description="Command names (verbs).")
    item: str | None = None
    item_tag: str | None = None
    target: str | None = Field(default=None, description="A character id, 'self' (the witness) or 'any'.")
    target_tag: str | None = None
    target_not_tag: str | None = None
    actor: str | None = None
    fact: str | None = Field(default=None, description="talk only: this fact was shared.")
    shout: bool | None = Field(default=None, description="talk only: said to everyone.")


class Appraisal(StrictModel):
    category: str
    detector: Detector
    change: int
    match: EventMatch | None = Field(default=None, description="event detector only.")
    manners: list[Manner] = Field(default_factory=list, description="manner detector only.")
    note: str = Field(default="", description="What the category means, for the NPC's judgment call.")


class ScheduleStep(StrictModel):
    turn: int = Field(ge=1)
    do: Node = Field(description='A command call: {"command": <id>, "params": {...}}.')
    unless: list[Node] = Field(default_factory=list, description="Requirements; any true skips the step.")


class Aim(StrictModel):
    from_turn: int = Field(ge=1)
    to_turn: int = Field(ge=1)
    goal: str
    prefer_commands: list[str] = Field(default_factory=list)
    when: list[Node] = Field(default_factory=list, description="Requirements that must all hold.")
    times: int | None = Field(default=None, ge=1, description=(
        "At most this many turns from this aim in the whole night (D47): a want that is refused is not pressed "
        "for ever. None: no limit."))
    every: int = Field(default=1, ge=1, description="Rounds between two turns from this aim (1: any round).")


class SeedEvent(StrictModel):
    """Something that happened before the first round (D47), put in the chronicle at round 0 so the people who
    were there remember it: the hunter's talk with the girl at the door. The intro tells the player the same
    story in prose; a seed is what the characters themselves carry."""

    kind: Literal["said", "notice"]
    actor: str | None = Field(default=None, description="Who spoke or acted.")
    to: list[str] = Field(default_factory=list, description="For `said`: whom it was said to.")
    words: str = Field(default="", description="For `said`: the words, as spoken.")
    text: str = Field(default="", description="For `notice`: what was seen. A `said` seed's text is built.")
    witnesses: list[str] = Field(description="Everyone who was there; each perceived it in full.")
    importance: Literal["low", "normal", "high"] = "high"


class Card(StrictModel):
    """Everything the character's own NPC call is given about itself. Static, so it caches."""

    appearance: str = Field(description="What anyone sees. The narrator may use it.")
    backstory: str
    goal: str
    secret: str = ""
    temperament: str
    behaviour: dict[str, str] = Field(default_factory=dict, description="Attitude label -> how it acts.")
    speech: str = ""


class CharacterDef(StrictModel):
    name: str = Field(description='As it reads mid-sentence: "the Innkeeper", "Red Riding Hood" (D48).')
    color: str | None = Field(None, description="The color of this name, one of CHARACTER_COLORS.")
    pos: Pos
    player: bool = False
    watchful: bool = False
    charisma: int = 0
    tags: list[str] = Field(default_factory=list)
    knows: list[str] = Field(default_factory=list, description="Facts held first-hand at the start.")
    card: Card | None = None
    inspect: str = ""
    inspect_reveals: list[str] = Field(default_factory=list)
    commands: list[str] = Field(description="Command ids on this character's menu.")
    start_scores: dict[str, int] = Field(
        default_factory=dict, description="Suspicion toward each character; '*' for everyone else.")
    appraisal: list[Appraisal] = Field(default_factory=list)
    alarming: list[EventMatch] = Field(default_factory=list, description="Perceived actions that grant a reaction.")
    guarded: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Fact -> attitude labels toward the listener that let this character share it. A "
        "persuaded character shares it anyway.")
    schedule: list[ScheduleStep] = Field(default_factory=list)
    aims: list[Aim] = Field(default_factory=list)

    @property
    def proper_name(self) -> str:
        """The name without its article: "the Innkeeper" -> "Innkeeper" (D48). Every text spells this part
        the same way; the article stays lowercase mid-sentence."""
        lowered = self.name.lower()
        return next((self.name[len(a):] for a in ("the ", "a ", "an ") if lowered.startswith(a)), self.name)

    @field_validator("color")
    @classmethod
    def _known_color(cls, color: str | None) -> str | None:
        if color is not None and color not in CHARACTER_COLORS:
            raise ValueError(f"color {color!r} is not one of {sorted(CHARACTER_COLORS)}")
        return color


class Rule(StrictModel):
    """`on: event` reacts to a command (match); `on: belief` fires when a character comes to believe
    all of `believes`; `on: round_end` is checked after every round. `requires` must also hold."""

    id: str
    on: Literal["event", "belief", "round_end"]
    match: EventMatch | None = None
    believes: list[str] = Field(default_factory=list)
    requires: list[Node] = Field(default_factory=list)
    then: list[Node] = Field(default_factory=list)
    look: str | None = Field(default=None, description=(
        "How the rule's outcome looks to everyone in the room, e.g. \"{target} jerks away from the silver\". "
        "Recorded in the chronicle when the rule fires; a rule with no look changes the world unseen."))
    importance: Literal["low", "normal", "high"] = "high"


class EndingDef(StrictModel):
    type: EndingType
    title: str
    epilogue: str


class StatusLook(StrictModel):
    """How a status reads to others in the room (D42). A status the world does not list shows by its name."""

    words: str = Field(default="", description="What others see, e.g. \"held still (tied down: cannot dodge)\".")
    hidden: bool = Field(default=False, description=(
        "Never shown to others: the engine's own bookkeeping (\"exposed\") or something no one can see by "
        "looking (a rented room). What witnesses learned reaches them as facts, not as a status."))


class Mood(StrictModel):
    """A passing state of mind the engine starts and ends; the NPC decides what to do with it (D40)."""

    feeling: str = Field(description="How it feels, shown to the NPC in the mood: a feeling, never an order.")
    keeps_guarded: bool = Field(default=True, description="Guarded facts stay unsaid while it lasts.")
    calmed_by: list[str] = Field(default_factory=list, description=(
        "Attitudes toward a speaker whose persuasion, said calmly or kindly, ends the mood early."))


class HandoverWords(StrictModel):
    """Words that hand something over, for the check that sends back a gesture or a line giving away an item
    the engine will not move (D46, D43.8). Matched whole, in one sentence with a word naming the item."""

    gesture: list[str] = Field(default_factory=lambda: [
        "hands", "gives", "passes", "slides", "tosses", "pushes", "sets down", "places"])
    speech: list[str] = Field(default_factory=lambda: ["here's", "here is", "take this", "take it", "have this"])
    not_after: list[str] = Field(default_factory=lambda: [
        "his", "her", "their", "my", "your", "its", "our", "the", "a", "both"], description=(
        "D53: a hand-over word right after one of these is a noun (\"eyes on his hands\"), not a deed."))
    window: int = Field(default=6, ge=1, description=(
        "D53: the item must be named within this many words after the hand-over word: the thing it acts on."))


class SocialRules(StrictModel):
    """Every number of the social layer, so no number lives in code (principle 2)."""

    attitude_bands: list[tuple[str, int]] = Field(
        description="(label, lowest score) from the lowest band up, e.g. [[cooperative, 0], [trustful, 20]...].")
    persuasion_dc: dict[str, int] = Field(description="Attitude label toward the speaker -> difficulty.")
    persuasion_die: int = 20
    hostile_score: int = 100
    accusation_hearsay: int = 30
    max_turns: int = Field(ge=1)
    npc_calls_per_round: int = 4
    witness_calls_per_round: int = Field(default=4, ge=0, description=(
        "Witness calls a round (D54): one per character who perceived something but got no turn, run in "
        "parallel, apart from the NPC turn budget. Past it, claims wait for the character's next call."))
    npc_order: list[str] = Field(default_factory=list, description="Tie order for NPC turns.")
    engagement_rounds: int = Field(default=1, description=(
        "How many rounds an exchange keeps two people talking with each other (D45): words with no one named "
        "go to the people of one's latest exchange within this many rounds."))
    handover: HandoverWords = Field(default_factory=HandoverWords)
    hearing: dict[Volume, Earshot] = Field(default_factory=default_hearing, description=(
        "How far each volume carries (D45)."))
    facing: Literal["north", "east", "south", "west"] = Field(default="north", description=(
        "Which way the player is taken to face when the layout is told in left/right words (D40)."))
    moods: dict[str, Mood] = Field(default_factory=dict, description="Status name -> mood (D40).")
    statuses: dict[str, StatusLook] = Field(default_factory=dict, description=(
        "Status name -> how others see it (D42)."))
    near_tiles: int = Field(default=2, description=(
        "For describing where people are: within this many tiles of a fixture is \"by\" it (scene, /look)."))
    speech_command: str = Field(default="talk", description=(
        "The command that says words aloud (params to and words). Speech lines in replies run as this "
        "command (D28); its manner is tone of voice, for manner_repeat_rounds."))
    manner_repeat_rounds: int = Field(default=3, description=(
        "A manner appraisal from speech (tone, not deeds) from the same person in the same category counts "
        "again only after this many rounds: repeated gruffness is not new information (D24)."))


class Objective(StrictModel):
    """What /state shows as the player's current objective, from what she knows (D26)."""

    text: str
    knows: list[str] = Field(default_factory=list, description="Facts the player must hold.")
    sure: bool = Field(default=False, description="Only if she holds them first-hand or worked them out.")


class SocialWorld(StrictModel):
    format: Literal["social"]
    schema_version: int
    world_id: str
    world_version: int
    title: str
    intro: str
    goal: str
    lore: list[str] = Field(default_factory=list)
    map: list[str]
    legend: dict[str, Terrain]
    areas: dict[str, Area]
    rules: SocialRules
    commands: dict[str, CommandDef]
    characters: dict[str, CharacterDef]
    items: dict[str, ItemDef]
    fixtures: dict[str, FixtureDef]
    facts: dict[str, FactDef]
    world_rules: list[Rule] = Field(default_factory=list)
    endings: dict[str, EndingDef]
    clock: list[str] = Field(default_factory=list, description="Blood moon progress text per turn (optional).")
    objectives: list[Objective] = Field(default_factory=list, description=(
        "Current objective for /state: the LAST entry whose facts the player holds wins; none -> goal."))
    seed: list[SeedEvent] = Field(default_factory=list, description=(
        "Events before the first round, in order: the chronicle starts with them (D47)."))

    def _placed_by_card(self) -> list[str]:
        """D49: an appearance describes the person, never where they stand. A card saying "by the front door"
        outlives the walk away from it, and the narrator placed the Hunter by the door while he stood beside
        the girl in the kitchen. Where someone is comes from the map.

        A placing phrase is refused: a preposition and an article, then a place's whole name, word by word,
        right after the article or after one word between (each word may be a prefix of the other, so "by the
        fire" matches the fireplace and "by the old front door" the front door). A place is a fixture's name or
        id, or a room's id. Matching whole names keeps "a scar on the back of his hand" from naming the back door.
        """
        articles = {"the", "a", "an"}
        places: list[tuple[list[str], str]] = []
        for fixture_id, fixture in self.fixtures.items():
            for label in {fixture.name or "", fixture_id.replace("_", " ")}:  # its name or its id
                words = [w for w in re.findall(r"[a-z]+", label.lower()) if w not in articles]
                places.append((words, f"fixture {fixture_id}"))
        places += [(re.findall(r"[a-z]+", area.lower()), f"room {area}") for area in self.areas]
        phrase = re.compile(r"\b(?:by|at|in|near|beside|on|behind|against|under|from)\s+(?:the|a|an)\s+"
                            r"((?:[a-z]+\s*){1,4})")

        def same(word: str, place: str) -> bool:
            return min(len(word), len(place)) >= 3 and (word.startswith(place) or place.startswith(word))

        def names(after: list[str], place: list[str]) -> bool:
            return any(len(after) - skip >= len(place)
                       and all(same(w, p) for w, p in zip(after[skip:], place, strict=False))
                       for skip in (0, 1))

        out = []
        for cid, d in self.characters.items():
            if d.card is None:
                continue
            for match in phrase.finditer(d.card.appearance.lower()):
                after = match.group(1).split()
                hit = next((where for place, where in places if place and names(after, place)), None)
                if hit:
                    out.append(f"characters.{cid}.card.appearance places them ({match.group(0).strip()!r}, "
                               f"{hit}): describe the person only; where they stand comes from the map")
                    break
        return out

    @model_validator(mode="after")
    def _check(self) -> "SocialWorld":
        # Late import: primitives import this module.
        from gm.engine.rules.primitives import check_node, shown_without_words

        problems: list[str] = []
        width = len(self.map[0])
        if any(len(row) != width for row in self.map):
            problems.append("map rows differ in length")
        players = [c for c, d in self.characters.items() if d.player]
        if len(players) != 1:
            problems.append(f"exactly one character must have player: true, found {players}")
        problems += self._placed_by_card()
        taken: dict[Pos, str] = {}
        for kind, table in (("characters", self.characters), ("fixtures", self.fixtures)):
            for name, d in table.items():
                if kind == "fixtures" and not self.is_floor(d.pos):
                    if self.room_of_fixture(name) is None:
                        problems.append(f"fixtures.{name}.pos {d.pos} is neither floor nor a wall beside a room")
                elif not self.is_floor(d.pos):
                    problems.append(f"{kind}.{name}.pos {d.pos} is not floor")
                if d.pos in taken:
                    problems.append(f"{kind}.{name}.pos overlaps {taken[d.pos]}")
                taken[d.pos] = name
        names = set(self.characters) | set(self.items) | set(self.fixtures) | set(self.facts) | set(self.areas)
        if len(names) != len(self.characters) + len(self.items) + len(self.fixtures) + len(self.facts) + len(
                self.areas):
            problems.append("handle ids must be unique across characters, items, fixtures, facts and areas")
        for name, item in self.items.items():
            if item.holder not in self.characters and item.holder not in self.fixtures:
                problems.append(f"items.{name}.holder {item.holder!r} is not a character or fixture")
        for name, fact in self.facts.items():
            for ref in [*fact.exposed_by, *fact.supported_by]:
                if ref not in self.facts:
                    problems.append(f"facts.{name} names unknown fact {ref!r}")
            if fact.kind == FactKind.ACCUSATION and fact.about not in self.characters:
                problems.append(f"facts.{name}: an accusation needs `about` naming a character")
        for name, d in self.characters.items():
            for command in d.commands:
                if command not in self.commands:
                    problems.append(f"characters.{name}.commands names unknown command {command!r}")
            verbs = [self.commands[c].name for c in d.commands if c in self.commands]
            if len(verbs) != len(set(verbs)):
                problems.append(f"characters.{name}: two menu commands share a name")
            for fact in [*d.knows, *d.inspect_reveals, *d.guarded]:
                if fact not in self.facts:
                    problems.append(f"characters.{name} names unknown fact {fact!r}")
            for other in d.start_scores:
                if other != "*" and other not in self.characters:
                    problems.append(f"characters.{name}.start_scores names unknown character {other!r}")
            if not d.player and d.card is None:
                problems.append(f"characters.{name} needs a card")
        for name, f in self.fixtures.items():
            problems += [f"fixtures.{name} reveals unknown fact {r!r}" for r in f.reveals if r not in self.facts]
            for node in f.on_arrive:
                problems += [f"fixtures.{name}.on_arrive: {p}" for p in check_node(node)]
        reacted_to = {verb for rule in self.world_rules if rule.on == "event" and rule.match
                      for verb in rule.match.command}
        for cid, command in self.commands.items():
            for node in [*command.requires, *command.effects]:
                problems += [f"commands.{cid}: {p}" for p in check_node(node)]
            # D43.5: a command must change something, or nothing in the world says it happened.
            if not command.effects and command.name not in reacted_to:
                problems.append(f"commands.{cid} has no effects and no event rule reacts to it: it would succeed "
                                "and change nothing")
            if not (command.broadcast and command.describe):
                problems += [f"commands.{cid}: {op} can be seen but the command neither broadcasts a describe nor "
                             "writes a notice" for op in shown_without_words(self, command.effects)]
        for name, f in self.fixtures.items():
            problems += [f"fixtures.{name}.on_arrive: {op} can be seen but no notice says so"
                         for op in shown_without_words(self, f.on_arrive)]
        for rule in self.world_rules:
            for node in [*rule.requires, *rule.then]:
                problems += [f"world_rules.{rule.id}: {p}" for p in check_node(node)]
            if not rule.look:
                problems += [f"world_rules.{rule.id}: {op} can be seen, so the rule needs a look (or a notice)"
                             for op in shown_without_words(self, rule.then)]
            problems += [f"world_rules.{rule.id} believes unknown fact {f!r}" for f in rule.believes
                         if f not in self.facts]
        for i, seed in enumerate(self.seed):
            named = [*seed.witnesses, *seed.to, *([seed.actor] if seed.actor else [])]
            problems += [f"seed[{i}] names unknown character {c!r}" for c in named if c not in self.characters]
            if seed.kind == "said" and not (seed.actor and seed.words):
                problems.append(f"seed[{i}]: a said seed needs an actor and words")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    # ------------------------------------------------------------------ helpers

    def is_floor(self, pos: Pos) -> bool:
        x, y = pos
        if not (0 <= y < len(self.map) and 0 <= x < len(self.map[0])):
            return False
        return self.legend[self.map[y][x]] == Terrain.FLOOR

    def area_of(self, pos: Pos) -> str | None:
        for name, area in self.areas.items():
            if area.contains(pos):
                return name
        return None

    def room_of_fixture(self, name: str) -> str | None:
        """The room a fixture belongs to. One set into a wall (D41) belongs to the room on its floor side."""
        x, y = self.fixtures[name].pos
        if self.is_floor((x, y)):
            return self.area_of((x, y))
        sides = [(x, y - 1), (x, y + 1), (x + 1, y), (x - 1, y)]
        return next((self.area_of(p) for p in sides if self.is_floor(p) and self.area_of(p)), None)

    @property
    def player_id(self) -> str:
        return next(c for c, d in self.characters.items() if d.player)

    def name_of(self, handle: str) -> str:
        """How any handle reads in text: a character's or fixture's name, else the id with spaces (D50)."""
        if handle in self.characters:
            return self.characters[handle].name
        if handle in self.fixtures and self.fixtures[handle].name:
            return self.fixtures[handle].name
        return handle.replace("_", " ")

    def command_id(self, actor: str, verb: str) -> str | None:
        """The id of the actor's command called `verb` (two commands may share a verb: detain by rope or rifle)."""
        return next((c for c in self.characters[actor].commands if self.commands[c].name == verb), None)

    def handle_type(self, name: str) -> HandleType | None:
        if name in self.characters:
            return HandleType.CHARACTER
        if name in self.items:
            return HandleType.ITEM
        if name in self.fixtures:
            return HandleType.FIXTURE
        if name in self.facts:
            return HandleType.FACT
        if name in self.areas:
            return HandleType.AREA
        if name in ("north", "south", "east", "west"):
            return HandleType.DIRECTION
        return None

    def label(self, score: int) -> str:
        """The attitude label for a suspicion score (the only form a model ever sees)."""
        chosen = self.rules.attitude_bands[0][0]
        for name, lowest in self.rules.attitude_bands:
            if score >= lowest:
                chosen = name
        return chosen


# ====================================================================== state


class Status(StrictModel):
    name: str
    target: str | None = None
    since: int = Field(description="Round it was set.")
    until: int | None = Field(default=None, description="Last round it lasts; None: until removed.")


class Belief(StrictModel):
    stance: Literal["believed", "doubted"]
    source: str = Field(description="self, seen, inspect, rule, or the character who said it.")
    strong: bool = Field(description="First-hand (self, seen, inspect, rule with a first-hand premise).")
    speakers: list[str] = Field(default_factory=list, description="Everyone who told it (hearsay support).")
    since: int = 0


class Claim(StrictModel):
    """A fact told to a listener, waiting for (or past) its believe/doubt verdict."""

    id: str
    fact: str
    speaker: str
    round: int
    stance: Literal["pending", "believed", "doubted"] = "pending"
    persuaded: bool = False
    exposed: bool = False


class ScoreChange(StrictModel):
    round: int
    npc: str
    toward: str
    category: str
    detector: str
    delta: int
    after: int
    cause: str | None = Field(default=None, description="The fact or claim the change rests on (for undo).")
    undone: bool = False


class ChronicleEvent(StrictModel):
    """One thing that happened, in order (D44). Witnesses are stamped when it happens and never worked out
    again: a view of the chronicle is a filter over them, so no one later "remembers" what they did not see.

        full     perceives `text` (sees the deed, hears the words)
        partial  perceives `partial` only (sees two people talk quietly; hears a shot from another room)
    """

    seq: int = Field(ge=0)
    round: int = Field(ge=0, description="0 for events seeded before play.")
    kind: Literal["said", "did", "refused", "rule", "notice", "inspected", "ending", "seed"]
    actor: str | None = None
    targets: list[str] = Field(default_factory=list)
    area: str | None = None
    text: str = Field(description="What a full witness perceives, in the third person.")
    partial: str | None = Field(default=None, description="What a partial witness perceives.")
    witnesses: dict[str, Literal["full", "partial"]] = Field(default_factory=dict)
    importance: Literal["low", "normal", "high"] = "normal"
    data: dict[str, Any] = Field(default_factory=dict, description=(
        "Structured detail for subscribers: command, params, manner, words, to, facts, shout, line, rule."))


class LastTurn(StrictModel):
    """An NPC's own last turn, told back to it next time, so a plan can run over several turns (D53). Private to
    that NPC: its intent was never heard by anyone."""

    round: int
    intent: str = ""
    result: str = ""


class CharacterState(StrictModel):
    pos: Pos
    alive: bool = True
    wounded: bool = False
    statuses: list[Status] = Field(default_factory=list)
    beliefs: dict[str, Belief] = Field(default_factory=dict)
    claims: list[Claim] = Field(default_factory=list)
    scores: dict[str, int] = Field(default_factory=dict)
    received: list[str] = Field(default_factory=list, description="Items ever received from someone.")
    acted_round: int = 0
    aim_turns: dict[str, list[int]] = Field(default_factory=dict, description=(
        "Aim index -> rounds that aim gave this character a turn (for `times` and `every`, D47)."))
    last_turn: LastTurn | None = Field(default=None, description="An NPC's own last turn and what came of it.")


class QueuedTurn(StrictModel):
    npc: str
    why: Literal["addressed", "reaction", "schedule", "aim"]
    detail: str = ""
    since: int = 0
    seq: int = Field(default=0, description="The chronicle event that gave the turn: replies follow it in order.")
    aim: int | None = Field(default=None, description="For `aim` turns: which of the NPC's aims (its index).")


class JournalLine(StrictModel):
    round: int
    text: str


class RefusedMessage(StrictModel):
    """A message that was not carried out, and what the player was told (D64)."""

    said: str
    told: str


class SocialState(StrictModel):
    format: Literal["social"] = "social"
    schema_version: int
    world_id: str
    world_version: int
    session_id: str
    round: int = Field(default=0, ge=0, description="Player messages so far (one message = one round).")
    characters: dict[str, CharacterState]
    holders: dict[str, str] = Field(description="Item -> character (or fixture) holding it.")
    fixtures: dict[str, str | None] = Field(default_factory=dict, description="Fixture -> its state.")
    score_log: list[ScoreChange] = Field(default_factory=list)
    journal: list[JournalLine] = Field(default_factory=list)
    shots: int = Field(default=0, description="Silver bullets fired (invariant: at most one).")
    ending: str | None = None
    next_id: int = Field(default=1, description="Counter for claim ids.")
    recent: list[dict[str, Any]] = Field(default_factory=list, description="Last player messages and readings.")
    last_refused: RefusedMessage | None = Field(default=None, description=(
        "The latest message that was not carried out, until one is: the interpreter reads a rephrasing or an "
        "answer against it (D64)."))
    chronicle: list[ChronicleEvent] = Field(default_factory=list, description=(
        "Everything that happened, in order, with who perceived it (D44). Rounds already played; the current "
        "round's events are added when the round is kept."))


class SocialEvent(StrictModel):
    """One line of events.jsonl in a social world: one player message and everything it caused."""

    schema_version: int
    session_id: str
    index: int = Field(ge=0)
    timestamp: str
    player_input: str
    round: int
    time_passed: bool
    reading: dict[str, Any] = Field(default_factory=dict)
    calls: list[dict[str, Any]] = Field(default_factory=list, description="Every model call with its raw replies.")
    dice: list[int] = Field(default_factory=list)
    records: list[dict[str, Any]] = Field(default_factory=list, description="Engine log, in order.")
    notices: list[dict[str, str]] = Field(default_factory=list)
    lines: list[dict[str, Any]] = Field(default_factory=list)
    queue: dict[str, Any] = Field(default_factory=dict)
    invariants: list[str] = Field(default_factory=list)
    narration: str = ""
    narration_source: str = "model"
    timings: dict[str, Any] = Field(default_factory=dict)
    state_before: SocialState
    state_after: SocialState
