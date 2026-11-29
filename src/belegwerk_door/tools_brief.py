"""The `instructions` tool: the brief of the profile's variant and the tool signatures."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Literal

from . import settings
from .formatting import _elapsed, _error
from .server import _READ_ONLY_CLOSED_CORPUS, _logged, _session_trace_id, mcp

type BriefSection = Literal["method", "register", "note", "verification", "honesty", "calling"]

# Contract F §F.5: `research` serves BRIEF.md unchanged; `legal` serves BRIEF_LEGAL.md, whose
# lines marked "[embeddings off]" / "[embeddings on]" are kept only under that setting and
# "[aussagewerk]" only while the profile's Aussagewerk store exists, and whose Beleg-Viewer
# links name the profile's services.viewer_port where "{viewer_port}" stands.
_brief_texts = {
    variant: Path(__file__).with_name(name).read_text(encoding="utf-8")
    for variant, name in (("research", "BRIEF.md"), ("legal", "BRIEF_LEGAL.md"))
}
_MARKED_LINE = re.compile(r"^\[(embeddings on|embeddings off|aussagewerk)\] ?(.*\n?)", re.MULTILINE)


def _brief() -> str:
    door = settings.current()
    kept = {"embeddings off" if door.embeddings == "off" else "embeddings on"}
    if door.aussagewerk_store.exists():
        kept.add("aussagewerk")
    return _MARKED_LINE.sub(
        lambda line: line[2] if line[1] in kept else "", _brief_texts[door.variant]
    ).replace("{viewer_port}", str(door.viewer_port))


def _calling_type(schema: dict[str, Any]) -> str:
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    if "anyOf" in schema:
        return " | ".join(_calling_type(item) for item in schema["anyOf"])
    if schema.get("type") == "array":
        return f"{_calling_type(schema.get('items', {}))}[]"
    return {"integer": "int", "number": "float", "boolean": "bool"}.get(
        schema.get("type", "any"), schema.get("type", "any")
    )


def _calling_brief() -> str:
    lines = ["Tool parameters (required arguments have no default):"]
    for name, tool in mcp._tool_manager._tools.items():
        schema = tool.parameters
        required = set(schema.get("required", []))
        arguments = []
        for parameter, parameter_schema in schema.get("properties", {}).items():
            value = f"{parameter}: {_calling_type(parameter_schema)}"
            if parameter not in required:
                value += f" = {json.dumps(parameter_schema.get('default'), ensure_ascii=False)}"
            arguments.append(value)
        lines.append(f"{name}({', '.join(arguments)})")
    return "\n".join(lines)


@mcp.tool(annotations=_READ_ONLY_CLOSED_CORPUS)
@_logged("instructions")
def instructions(section: BriefSection | None = None) -> dict[str, Any]:
    """Return the working brief for using Belegwerk; call it once per session before the first search."""
    started = time.perf_counter()
    try:
        brief = _brief()
        # A heading is "## <key>", optionally followed by a title ("## method — Suchen").
        sections = dict(
            re.findall(r"^## ([a-z]+)\b[^\n]*\n(.*?)(?=^## |\Z)", brief, re.MULTILINE | re.DOTALL)
        )
        if section is None:
            text = brief
            returned_section = "all"
        elif section == "calling":
            text = _calling_brief()
            returned_section = section
        elif section in sections:
            text = sections[section].strip()
            returned_section = section
        else:
            raise ValueError(
                "section must be method, register, note, verification, honesty, or calling"
            )
        trace_id = _session_trace_id()
        return {
            "section": returned_section,
            "text": text,
            "trace_id": trace_id,
            "meta": {"latency_ms": _elapsed(started), "trace_id": trace_id},
        }
    except ValueError as exc:
        return _error(started, str(exc))
