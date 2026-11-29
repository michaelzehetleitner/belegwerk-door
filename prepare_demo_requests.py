"""Prepare invented demo drafts and viewer files from verified Belegwerk passages.

No statement is entered. The human owner submits/reviews the waiting list separately.
Run with Python 3.12 and --aussagewerk-system /path/to/aussagewerk/system.
Requires the isolated demo profile and its local Belegwerk HTTP door.
"""

import argparse
import json
import os
import sys
import time
import tomllib
from pathlib import Path


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    path.chmod(0o600)


def prepare_demo_requests(call, data):
    started = time.perf_counter()
    brief = call("instructions")
    trace = brief["trace_id"]
    calling = call("instructions", section="calling")
    write_json(data / "demo/brief.json", brief)
    write_json(data / "demo/calling.json", calling)
    hits = call(
        "search", query="amberleaf", mode="lexical", limit=3, fallback=False, trace_id=trace
    )
    if not hits.get("hits"):
        raise RuntimeError("No amberleaf hit: check scanned-page OCR and the demo index")
    doc_id = hits["hits"][0]["doc_id"]
    quotations = [
        "In the invented dataset, spaced labels reduced mean sorting time from 42 seconds to 36 seconds.",
        "The mock study cannot support conclusions about real participants.",
    ]
    evidence, reports = [], []
    for quotation in quotations:
        found = call(
            "search",
            query=quotation,
            mode="lexical",
            limit=3,
            doc_ids=[doc_id],
            fallback=False,
            trace_id=trace,
        )
        hit = found["hits"][0]
        read = call(
            "read", doc_id=doc_id, chunk_id=hit["chunk_id"], context_chars=500, trace_id=trace
        )
        position = read["text"].index(quotation)
        source_quote = read["text"][position : position + len(quotation)]
        start = read["window_start"] + position
        cited = call(
            "cite",
            doc_id=doc_id,
            quote=source_quote,
            expected_start=start,
            expected_end=start + len(source_quote),
            trace_id=trace,
        )
        locators = cited.get("locators", [])
        if cited.get("status") != "verified" or len(locators) != 1 or not locators[0]["exact"]:
            raise RuntimeError("Passage was not verified exactly: " + json.dumps(cited))
        locator = locators[0]
        evidence.append(
            {
                "doc_id": doc_id,
                "text_start": locator["text_start"],
                "text_end": locator["text_end"],
                "quote": source_quote,
            }
        )
        reports.append({"search": found, "read": read, "cite": cited})
    register = call("trace", trace_id=trace)
    write_json(
        data / "demo/passages.json", {"ocr_search": hits, "passages": reports, "register": register}
    )
    claims = [
        (
            "result",
            "The fictional paper reports invented mean sorting times of 42 and 36 seconds.",
            [evidence[0]],
        ),
        (
            "limit",
            "The fictional paper's mock study provides no evidence about real participants.",
            [evidence[1]],
        ),
        (
            "conclusion",
            "The reported mock difference must not be used as evidence about real participants.",
            evidence,
        ),
    ]
    request = {
        "name": "academic-demo",
        "title": "Invented academic example",
        "context": f"Wholly fictional exercise. {trace}; {brief['text'].splitlines()[0]}. "
        "Verify source wording, preserve human review and make no real-world claim.",
        "records": [
            {
                "label": label,
                "text": claim,
                "text_lang": "en",
                "belege": belege,
                "origin": f"{trace}: fictional academic demonstration",
                "proposed": "agent_interpretation",
                "assessment": "Invented content only; review in the PDF.",
                "similar": [],
            }
            for label, claim, belege in claims
        ],
    }
    write_json(data / "demo/waiting-request.json", request)
    notes = {
        "title": "Fictional sorting example",
        "origin": trace,
        "boxes": [
            {
                "comment": "Mock numbers are suitable for testing, never for real inference.",
                "belege": evidence,
            },
            {"ref": {"list": "academic-demo", "label": "result"}},
            {"ref": {"list": "academic-demo", "label": "limit"}},
        ],
    }
    chain = {
        "title": "Why the mock difference is not real evidence",
        "origin": trace,
        "rows": [
            {"key": "result", "ref": {"list": "academic-demo", "label": "result"}},
            {"key": "limit", "ref": {"list": "academic-demo", "label": "limit"}},
        ],
        "transitions": [
            {
                "from": ["limit"],
                "to": "result",
                "type": "qualifies",
                "note": "The limitation bounds the interpretation of the reported values.",
            }
        ],
        "conclusion": {
            "ref": {"list": "academic-demo", "label": "conclusion"},
            "from": ["result", "limit"],
            "open": [],
        },
    }
    write_json(data / "viewer/notes/academic-demo.json", notes)
    write_json(data / "viewer/chains/academic-demo.json", chain)
    summary = {
        "doc_id": doc_id,
        "trace_id": trace,
        "viewer": f"/viewer/{doc_id}#notiz=academic-demo",
        "drafts": 3,
        "passages_verified": 2,
        "wall_seconds": round(time.perf_counter() - started, 3),
        "spend_usd": 0,
    }
    write_json(data / "demo/preparation-result.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aussagewerk-system", type=Path, required=True)
    args = parser.parse_args()
    data = Path(os.environ["BELEGWERK_DATA"]).expanduser().resolve()
    config = tomllib.loads((data / "profile.toml").read_text())
    if config.get("library", {}).get("store") != "academic-demo":
        parser.error("Use a separate academic-demo data profile")
    if config.get("features", {}).get("embeddings") != "off":
        parser.error("The demo requires embeddings off")
    if (data / "demo/waiting-request.json").exists():
        parser.error("Demo request already exists; preserve it and review its current state")
    sys.path.insert(0, str(args.aussagewerk_system.resolve()))
    from belegwerk_client import Door

    door = Door(None)
    print(json.dumps(prepare_demo_requests(door.call, data)))


if __name__ == "__main__":
    main()
