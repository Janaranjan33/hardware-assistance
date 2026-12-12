"""Question routing, optional local Ollama tool-calling, and grounded answers."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from .inspector import TOOLS

SYSTEM_PROMPT = """You are a Linux laptop hardware assistant.
Answer only from the tool results provided in this conversation.
If information is missing, say you cannot determine it; never guess.
You may call only the provided read-only hardware tools.
Do not suggest shell commands or request arbitrary command execution.
Explain technical facts in plain language and keep answers concise."""


def _intent(question: str) -> list[str]:
    q = question.lower()
    selected = []
    patterns = {
        "get_memory": r"\b(ram|memory|upgrade|slot|capacity)\b",
        "get_cpu": r"\b(cpu|processor|core|thread)\b",
        "get_storage": r"\b(ssd|hdd|disk|storage|drive)\b",
        "get_gpu": r"\b(gpu|graphics|graphic|nvidia|amd|intel arc)\b",
        "get_motherboard": r"\b(motherboard|mainboard|system board)\b",
    }
    for tool, pattern in patterns.items():
        if re.search(pattern, q):
            selected.append(tool)
    return selected or list(TOOLS.keys())


def _format_answer(question: str, facts: dict[str, Any]) -> str:
    q = question.lower()
    parts = []
    if "memory" in facts:
        m = facts["memory"]
        if re.search(r"\b(upgrade|slot|capacity|add|more ram)\b", q):
            if m.get("installed_gb") is not None:
                parts.append(f"Linux reports about {m['installed_gb']} GB of memory visible to the operating system.")
            if m.get("memory_slots") is not None:
                used = m.get("used_slots")
                parts.append(f"The firmware reports {m['memory_slots']} memory slot(s)" +
                             (f", with {used} occupied." if used is not None else "."))
            else:
                parts.append("I couldn't read the number of RAM slots. This often requires permission to access firmware information.")
            if m.get("maximum_capacity_gb") is not None:
                parts.append(f"The firmware reports a maximum memory capacity of {m['maximum_capacity_gb']} GB.")
            else:
                parts.append("The laptop's maximum supported RAM capacity wasn't available, so I won't guess.")
            if m.get("modules"):
                parts.append("Detected memory module(s): " + "; ".join(
                    f"{x['size']} in {x['slot']} ({x['speed']})" for x in m["modules"]
                ) + ".")
        else:
            if m.get("installed_gb") is not None:
                parts.append(f"Linux reports approximately {m['installed_gb']} GB of memory visible to the operating system.")
            if m.get("available_gb") is not None:
                parts.append(f"About {m['available_gb']} GB is currently available to applications.")
            if not parts:
                parts.append("I couldn't read the system memory information.")
    if "cpu" in facts:
        c = facts["cpu"]
        parts.append("CPU: " + (c.get("model") or "model unavailable") +
                     (f", {c['cores']} cores" if c.get("cores") is not None else "") +
                     (f", {c['threads']} threads" if c.get("threads") is not None else "") + ".")
    if "storage" in facts:
        devices = facts["storage"].get("devices", [])
        if devices:
            parts.append("Storage: " + "; ".join(
                f"{d['model']} ({d['size_gb']} GB, {d['kind']})" for d in devices
            ) + ".")
        else:
            parts.append("I couldn't identify any storage devices from lsblk.")
    if "gpu" in facts:
        devices = facts["gpu"].get("devices", [])
        parts.append("Graphics: " + ("; ".join(devices) if devices else "no GPU details were available") + ".")
    if "motherboard" in facts:
        b = facts["motherboard"]
        label = " ".join(x for x in [b.get("vendor"), b.get("model"), b.get("version")] if x)
        parts.append("Motherboard: " + (label or "details unavailable") + ".")
    return " ".join(parts) if parts else "I couldn't find reliable information for that question."


def _ollama_chat(messages: list[dict[str, Any]], model: str, host: str) -> dict[str, Any]:
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "stream": False,
        "tools": [
            {"type": "function", "function": {
                "name": name,
                "description": f"Read-only inspection: {name.replace('get_', '')} details",
                "parameters": {"type": "object", "properties": {}, "required": []}
            }} for name in TOOLS
        ],
    }).encode()
    request = urllib.request.Request(
        host.rstrip("/") + "/api/chat", data=payload,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode())


class HardwareAssistant:
    def __init__(self, use_ollama: bool = False, model: str = "qwen2.5:3b",
                 host: str = "http://localhost:11434"):
        self.use_ollama = use_ollama
        self.model = model
        self.host = host
        self.messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.last_facts: dict[str, Any] = {}

    def answer(self, question: str) -> str:
        if self.use_ollama:
            try:
                return self._answer_with_ollama(question)
            except (OSError, urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
                # Keep the app usable if Ollama is unavailable or returns an unexpected response.
                fallback = self._answer_deterministic(question)
                return fallback + "\n\n(Local AI model unavailable; used the built-in answer mode.)"
        return self._answer_deterministic(question)

    def _answer_deterministic(self, question: str) -> str:
        facts = {}
        for name in _intent(question):
            facts[name.removeprefix("get_")] = TOOLS[name]()
        self.last_facts.update(facts)
        return _format_answer(question, facts)

    def _answer_with_ollama(self, question: str) -> str:
        self.messages.append({"role": "user", "content": question})
        for _ in range(4):
            response = _ollama_chat(self.messages, self.model, self.host)
            message = response.get("message", {})
            self.messages.append(message)
            calls = message.get("tool_calls", [])
            if not calls:
                return message.get("content") or "I couldn't produce an answer."
            for call in calls:
                function = call.get("function", {})
                name = function.get("name")
                # Strict dispatch: model-supplied arguments are ignored; no shell is exposed.
                if name not in TOOLS:
                    continue
                result = TOOLS[name]()
                self.last_facts[name.removeprefix("get_")] = result
                self.messages.append({
                    "role": "tool",
                    "name": name,
                    "content": json.dumps(result),
                })
        return _format_answer(question, self.last_facts)
