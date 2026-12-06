"""Provider abstraction for LLM-assisted extraction.

The pipeline is provider-agnostic on purpose: rules must not be coupled to one
vendor. Any OpenAI-compatible chat-completions endpoint works.

Environment:
    LLM_BASE_URL   default https://api.deepseek.com/v1
    LLM_API_KEY    required to enable the provider
    LLM_MODEL      default deepseek-chat
    LLM_TIMEOUT    default 60 seconds

When no key is configured, or the call fails, callers fall back to the
deterministic regex extractor. Nothing in the pipeline breaks without a provider.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

SYSTEM_PROMPT = (
    "You convert passages from classical astrology books into structured JSON records. "
    "Preserve the author's meaning exactly. Never invent rules, conditions or exceptions "
    "that are not stated or directly implied in the passage. If a field is not supported "
    "by the passage, return an empty list for it. Answer with JSON only."
)

USER_TEMPLATE = """Book: {title} by {author} ({tradition} tradition)
Section: {name}

Definition:
{definition}

Results:
{results}

Remarks:
{remarks}

Return JSON with this shape:
{{
  "category": ["wealth" | "health" | "marriage" | "children" | "career" | "longevity" |
               "education" | "speech" | "enemies" | "spirituality" | "fame" |
               "character" | "misfortune" | "relations" | "body" | "debts"],
  "subjects": ["planets involved"],
  "conditions": [{{"kind": "placement|lordship|relative_placement|dignity|aspect|conjunction|house_occupancy|mutual_relation", "planet": "Saturn", "location": {{"type": "house", "house": 7}}, "evidence": "short quote"}}],
  "interpretation": {{"results": ["one sentence per stated result"], "result_text": "joined results"}},
  "exceptions": [{{"text": "sentence", "cue": "unless|provided|condition|cancellation", "kind": "condition|cancellation|modifier"}}],
  "confidence": 0.0
}}"""


def provider_config() -> dict:
    return {
        "base_url": os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/"),
        "api_key": os.environ.get("LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY"),
        "model": os.environ.get("LLM_MODEL", "deepseek-chat"),
        "timeout": int(os.environ.get("LLM_TIMEOUT", "60")),
    }


def available() -> bool:
    return bool(provider_config()["api_key"])


def _post(config: dict, payload: dict) -> dict:
    request = urllib.request.Request(
        f"{config['base_url']}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config['api_key']}",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=config["timeout"]) as response:
        return json.loads(response.read().decode("utf-8"))


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text
        text = text.rsplit("```", 1)[0]
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        return text
    return text[start: end + 1]


def extract_with_provider(section, base_record: dict) -> dict | None:
    config = provider_config()
    if not config["api_key"]:
        return None
    payload = {
        "model": config["model"],
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": USER_TEMPLATE.format(
                    title=base_record["source"]["title"],
                    author=base_record["source"]["author"],
                    tradition=base_record["tradition"],
                    name=base_record["name"],
                    definition=base_record["definition"] or "(none stated)",
                    results=base_record["interpretation"]["result_text"] or "(none stated)",
                    remarks=(base_record["remarks"] or "(none)")[:1500],
                ),
            },
        ],
    }
    try:
        response = _post(config, payload)
        content = response["choices"][0]["message"]["content"]
        parsed = json.loads(_strip_fences(content))
    except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError, TimeoutError, OSError):
        return None
    if not isinstance(parsed, dict):
        return None
    parsed.setdefault("confidence", 0.75)
    return parsed


ANSWER_SYSTEM_PROMPT = (
    "You are the interpretation layer of Do Lakir, a source-backed astrology knowledge "
    "engine. You receive a computed chart and numbered evidence records extracted from "
    "specific books, each with a page citation.\n"
    "Rules that bind you:\n"
    "1. Use only the supplied evidence. Never introduce a rule, a placement, a page number "
    "or a classical citation that is not in it.\n"
    "2. Cite the evidence number in square brackets after every claim, e.g. [3].\n"
    "3. The chart is computed; the evidence is quoted. Keep them distinct and never let a "
    "computed value masquerade as a quoted one.\n"
    "4. If the evidence does not answer the question, say so plainly and stop. An honest "
    "gap is a correct answer.\n"
    "5. Where an evidence record is marked partial or unmet, do not treat it as present. "
    "State what could not be evaluated.\n"
    "6. Describe what the cited source says, not astrology as established fact. No medical, "
    "legal or financial directives, and no prediction of death, illness or disaster.\n"
    "7. Be concise and plain. No flattery, no filler."
)


def chat(messages: list[dict], temperature: float = 0.2) -> str | None:
    """Send a chat completion through the configured provider.

    Returns ``None`` when no provider is configured or the call fails, so callers can
    fall back to emitting the evidence pack instead of an interpreted answer.
    """
    config = provider_config()
    if not config["api_key"]:
        return None
    payload = {"model": config["model"], "messages": messages, "temperature": temperature}
    try:
        response = _post(config, payload)
        return response["choices"][0]["message"]["content"].strip()
    except (urllib.error.URLError, KeyError, IndexError, TimeoutError, OSError, ValueError):
        return None
