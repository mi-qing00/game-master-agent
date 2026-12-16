"""Check that your Zhipu key works and that the model returns usable JSON.

    python scripts/smoke_test_zhipu.py

Tries both Zhipu endpoints (international z.ai and mainland bigmodel.cn), with
and without JSON mode, and tells you which line to put in .env.
"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openai import OpenAI  # noqa: E402

from gm.core.config import ENDPOINTS, load_dotenv  # noqa: E402
from gm.tool_engine.engine import observe  # noqa: E402
from gm.tool_engine.prompts import build_system_prompt, observation_message, parse_action  # noqa: E402
from gm.tool_engine.storage import load_world, new_state  # noqa: E402


def main() -> None:
    load_dotenv()
    key = os.environ.get("ZAI_API_KEY")
    if not key:
        sys.exit("ZAI_API_KEY is missing. Add it to .env first.")
    model = os.environ.get("ZAI_MODEL", "glm-5.3-flash")

    world = load_world()
    messages = [
        {"role": "system", "content": build_system_prompt(world, 3)},
        {
            "role": "user",
            "content": observation_message(observe(world, new_state(world, "smoke")), "walk over to the merchant", []),
        },
    ]

    working = None
    for label, base_url in ENDPOINTS.items():
        client = OpenAI(api_key=key, base_url=base_url, timeout=60, max_retries=0)
        for json_mode in (True, False):
            kwargs = {"model": model, "messages": messages, "temperature": 0.6}
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            started = time.perf_counter()
            try:
                response = client.chat.completions.create(**kwargs)
            except Exception as exc:
                print(f"[{label:13}] json_mode={json_mode!s:5}  FAILED  {type(exc).__name__}: {str(exc)[:160]}")
                break  # a bad key or endpoint fails both modes the same way
            seconds = time.perf_counter() - started
            text = response.choices[0].message.content or ""
            proposal, problem = parse_action(text)
            verdict = f"OK  {json.dumps(proposal)}" if proposal else f"UNPARSEABLE ({problem}): {text[:120]!r}"
            print(f"[{label:13}] json_mode={json_mode!s:5}  {seconds:5.1f}s  {verdict}")
            if proposal and working is None:
                working = (label, base_url)

    print()
    if working:
        print(f"Use the {working[0]} endpoint. Add this line to .env:")
        print(f"ZAI_BASE_URL={working[1]}")
    else:
        print("No endpoint worked. Check the key, the account balance, and the model name (ZAI_MODEL).")


if __name__ == "__main__":
    main()
