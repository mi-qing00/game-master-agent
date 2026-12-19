"""The model gateway: each role is served by its profile, every call names its model, and usage is totalled
without hiding calls whose tokens were not reported."""

import pytest

from gm.agents.client import ModelReply
from gm.agents.harness import call_model
from gm.agents.profiles import ROLE_DEFAULTS, AgentProfile, AgentSettings
from gm.agents.usage import Usage
from gm.agents.zhipu import ZhipuClient

ROLE_ENV = [f"ZAI_{kind}_{role.upper()}" for role in ROLE_DEFAULTS for kind in ("MODEL", "REASONING")]


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr("gm.agents.profiles.load_dotenv", lambda: None)
    for name in ["ZAI_MODEL", "ZAI_BASE_URL", "ZAI_TEMPERATURE", "ZAI_TIMEOUT_S", *ROLE_ENV]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ZAI_API_KEY", "test-key")
    return monkeypatch


def test_default_profiles_keep_todays_settings(env):
    settings = AgentSettings.from_env()
    assert {role: (p.model, p.reasoning, p.json_mode) for role, p in settings.profiles.items()} == {
        "planner": ("glm-5.3-flash", "low", True),
        "npc": ("glm-5.3-flash", "low", False),
        "narrator": ("glm-5.3-flash", "low", False),
        "judge": ("glm-5.3-flash", "high", False),
    }


def test_one_roles_model_and_reasoning_can_be_changed_alone(env):
    env.setenv("ZAI_MODEL_NPC", "glm-other")
    env.setenv("ZAI_REASONING_NARRATOR", "off")
    settings = AgentSettings.from_env()
    assert settings.profile("npc").model == "glm-other"
    assert settings.profile("planner").model == "glm-5.3-flash"
    assert settings.profile("narrator").reasoning == "off"
    assert settings.models == ["glm-5.3-flash", "glm-other"]


def test_a_missing_key_or_a_bad_setting_fails_with_its_name(env):
    env.setenv("ZAI_REASONING_NPC", "extreme")
    with pytest.raises(ValueError, match="extreme"):
        AgentSettings.from_env()
    env.delenv("ZAI_API_KEY")
    with pytest.raises(RuntimeError, match="ZAI_API_KEY"):
        AgentSettings.from_env()


def test_an_unknown_role_is_refused_by_name(env):
    with pytest.raises(KeyError, match="villain"):
        AgentSettings.from_env().profile("villain")


def test_json_mode_comes_from_the_profile_not_the_role_name(env):
    client = ZhipuClient(AgentSettings.from_env())
    messages = [{"role": "user", "content": "hi"}]
    assert client.request(messages, "planner")["response_format"] == {"type": "json_object"}
    assert "response_format" not in client.request(messages, "npc")
    custom = AgentSettings(api_key="k", base_url="u", timeout_s=1.0,
                           profiles={"npc": AgentProfile(model="m", json_mode=True)})
    assert ZhipuClient(custom).request(messages, "npc")["response_format"] == {"type": "json_object"}


class _Answering:
    model = "fake"

    def __init__(self, reply: ModelReply) -> None:
        self._reply = reply

    def reply(self, messages, role):
        return self._reply


def test_a_call_record_names_the_model_that_answered():
    llm = _Answering(ModelReply(text="Hello.", model="glm-x", prompt_tokens=10, completion_tokens=2))
    _, record = call_model(llm, key="k", role="narrator", actor="narrator", why="test", version="v", system="s",
                           user="u", schema=None, default="")
    assert record.model == "glm-x"
    assert (record.prompt_tokens, record.completion_tokens) == (10, 2)


def test_usage_totals_by_role_and_model_and_counts_unreported_tokens_apart():
    usage = Usage()
    for reply, role in [(ModelReply(text="a", model="m1", prompt_tokens=100, completion_tokens=20), "npc"),
                        (ModelReply(text="b", model="m1", prompt_tokens=50, completion_tokens=5), "npc"),
                        (ModelReply(text="c", model="m2"), "narrator")]:
        _, record = call_model(_Answering(reply), key="k", role=role, actor="x", why="t", version="v", system="s",
                               user="u", schema=None, default="")
        usage.add(record)
    npc = usage.by_role_model[("npc", "m1")]
    assert (npc.calls, npc.prompt_tokens, npc.completion_tokens) == (2, 150, 25)
    narrator = usage.by_role_model[("narrator", "m2")]
    assert narrator.calls_without_tokens == 1 and narrator.tokens == 0
    assert usage.total().tokens == 175
    assert "1 without token counts" in usage.summary()


def test_a_session_totals_every_call_of_its_rounds():
    from gm.core.dice import Dice
    from gm.engine.session.loop import SocialLoop
    from tests.rules_world import fresh_rules
    from tests.social_support import Script, act

    world, state = fresh_rules()
    loop = SocialLoop(world, state, Script([act("inspect", params={"target": "hearth"})]),
                      dice=Dice(scripted=[10] * 20))
    outcome = loop.run_round("look at the hearth")
    assert loop.usage.total().calls == len(outcome.calls) > 0
