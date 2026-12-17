"""Schemas for a social world (format "social"): typed handles, commands as data, facts, rules.

A social world is a set of characters on a grid who talk, give, inspect and act through commands
declared in the world file. Nothing about a particular world lives in code: Python only provides
the primitives (requirements, effects, detectors) that the data combines. See
docs/briefs/blood-moon.md (C1 to C4) and docs/briefs/blood-moon-decisions.md (D2).
"""

from enum import StrEnum
from typing import Any, Literal

from pydantic import Field, model_validator

from gm.models.base import Pos, StrictModel
from gm.models.enums import Terrain

SOCIAL_FORMAT = "social"
SOCIAL_SCHEMA_VERSION = 2  # 2: the chronicle replaces character memory and carried turns (D44)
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
    requires: list[Node] = Field(default_factory=list)
    effects: list[Node] = Field(default_factory=list)
    manner: Manner | None = Field(default=None, description="Manner this command always carries (detain: violent).")
    aimed: str | None = Field(default=None, description="Parameter naming who the action is aimed at.")
    broadcast: bool = Field(default=True, description="Watchful characters in the area see it happen.")
    describe: str = Field(default="", description="How it looks, e.g. '{actor} gives the {item} to {target}'.")
    reply: bool = Field(default=False, description="The aimed-at NPC gets an addressed reply turn (give, detain).")
    heard_afar: str = Field(default="", description="What everyone in the other rooms hears when it happens, "
                            "e.g. 'A gunshot cracks from the {area}.' Empty: it is not heard beyond the room.")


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
    name: str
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
    standoff_on_hostile: bool = Field(default=False, description="Raises a weapon at anyone it turns hostile to.")
    standoff_notice: str = Field(default="{actor} raises a weapon at {target}.")
    guarded: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Fact -> attitude labels toward the listener that let this character share it. A "
        "persuaded character shares it anyway.")
    schedule: list[ScheduleStep] = Field(default_factory=list)
    aims: list[Aim] = Field(default_factory=list)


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
    npc_order: list[str] = Field(default_factory=list, description="Tie order for NPC turns.")
    conversation_idle_rounds: int = 1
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

    @model_validator(mode="after")
    def _check(self) -> "SocialWorld":
        from gm.social.primitives import check_node  # late import: primitives import this module

        problems: list[str] = []
        width = len(self.map[0])
        if any(len(row) != width for row in self.map):
            problems.append("map rows differ in length")
        players = [c for c, d in self.characters.items() if d.player]
        if len(players) != 1:
            problems.append(f"exactly one character must have player: true, found {players}")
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
        for cid, command in self.commands.items():
            for node in [*command.requires, *command.effects]:
                problems += [f"commands.{cid}: {p}" for p in check_node(node)]
        for rule in self.world_rules:
            for node in [*rule.requires, *rule.then]:
                problems += [f"world_rules.{rule.id}: {p}" for p in check_node(node)]
            problems += [f"world_rules.{rule.id} believes unknown fact {f!r}" for f in rule.believes
                         if f not in self.facts]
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


class Conversation(StrictModel):
    id: str
    area: str
    participants: list[str]
    last_spoken: int


class QueuedTurn(StrictModel):
    npc: str
    why: Literal["addressed", "reaction", "schedule", "aim"]
    detail: str = ""
    since: int = 0
    seq: int = Field(default=0, description="The chronicle event that gave the turn: replies follow it in order.")


class JournalLine(StrictModel):
    round: int
    text: str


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
    conversations: list[Conversation] = Field(default_factory=list)
    score_log: list[ScoreChange] = Field(default_factory=list)
    journal: list[JournalLine] = Field(default_factory=list)
    shots: int = Field(default=0, description="Silver bullets fired (invariant: at most one).")
    ending: str | None = None
    next_id: int = Field(default=1, description="Counter for claim and conversation ids.")
    recent: list[dict[str, Any]] = Field(default_factory=list, description="Last player messages and readings.")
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
