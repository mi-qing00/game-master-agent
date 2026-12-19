"""Prompts and briefings for a social world, one module per model role. Each briefing is built only from
what that actor knows (principle 5) and shows labels, never numbers (principle 2).

Static parts (the system prompt: card, menu, judgment table, reply format) stay identical between calls so the
provider can cache the prefix; the changing part goes last and stays short (C5).

  views.py        what each actor knows and sees, shared by every prompt
  interpreter.py  reads the player's message into lines and one deed
  npc.py          one NPC's turn, plus the witness and one-werewolf choice calls
  narrator.py     the narration, and the dialogue printed word for word after it
"""
