"""Luckproof MCP server (stdio). Needs Python 3.9+ and no packages."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claims  # noqa: E402
import leakage  # noqa: E402
import store  # noqa: E402
import validate  # noqa: E402

VERSION = "0.5.0"
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
NAME = {"type": "string", "maxLength": 200}
TEXT = {"type": "string", "maxLength": 5000}
PATH = {"type": "string", "maxLength": 4096}
N, B, OBJECT = ({"type": t} for t in ("number", "boolean", "object"))
COUNT = {"type": "integer", "minimum": 0, "maximum": 10**12}
SEEDS = {"type": "array", "items": {"type": ["string", "integer"], "maxLength": 200}, "maxItems": 1000}
SCORES = {"type": "array", "items": N, "maxItems": 100_000}


def d(schema, text):
    """Add a description to a schema."""
    return {**schema, "description": text}


def tool(fn, name, desc, props, required, read_only):
    """Pair a function with its MCP definition."""
    return name, (
        fn,
        {
            "name": name,
            "description": desc,
            "inputSchema": {
                "type": "object",
                "properties": props,
                "required": required,
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": read_only, "destructiveHint": False, "openWorldHint": False},
        },
    )


STATUS = {"type": "string", "enum": list(store.STATUSES)}

TOOLS = dict(
    [
        tool(
            store.log_run,
            "log_run",
            "Save a variant's runs in one call. Include failed and abandoned runs.",
            {
                "experiment": d(NAME, "Same name for every variant compared"),
                "variant": NAME,
                "metric": NAME,
                "scores": d({**SCORES, "maxItems": 1000}, "One per run"),
                "seeds": d(SEEDS, "Same order as scores"),
                "eval_set": d(NAME, "Name and version"),
                "status": STATUS,
                "hypothesis": TEXT,
                "config": d(OBJECT, "Settings that define the variant"),
                "notes": d(TEXT, "What was learned"),
            },
            ["experiment", "variant"],
            False,
        ),
        tool(
            store.search_runs,
            "search_runs",
            "Find past runs, one line per variant. Fields shared by all lines are under 'all'.",
            {
                "query": d(TEXT, "Keywords"),
                "experiment": NAME,
                "status": STATUS,
                "limit": {**COUNT, "minimum": 1, "maximum": 200},
                "detail": d(B, "Every run in full. Long"),
            },
            [],
            True,
        ),
        tool(
            store.void_run,
            "void_run",
            "Exclude a run logged by mistake, never one with a bad score.",
            {"run_id": {**COUNT, "maximum": 2**62}, "reason": TEXT},
            ["run_id", "reason"],
            False,
        ),
        tool(
            claims.verify_claim,
            "verify_claim",
            "Test whether a gain is larger than noise. Give one source: logged runs (experiment, baseline, candidate, "
            "metric), score lists, or correct/total counts.",
            {
                "higher_is_better": d(B, "false for loss or error"),
                "experiment": NAME,
                "baseline": d(NAME, "Variant name"),
                "candidate": d(NAME, "Variant name"),
                "metric": NAME,
                "eval_set": NAME,
                "baseline_scores": SCORES,
                "candidate_scores": SCORES,
                "baseline_correct": COUNT,
                "baseline_total": COUNT,
                "candidate_correct": COUNT,
                "candidate_total": COUNT,
                "paired": d(B, "Only if entry i on both sides is the same example or data split"),
                "variants_tried": d({**COUNT, "minimum": 1, "maximum": 1_000_000}, "Include unlogged ones"),
                "min_effect": d({**N, "minimum": 0}, "Smallest gain worth having"),
                "alpha": d({**N, "exclusiveMinimum": 0, "maximum": 0.2}, "Default 0.05"),
            },
            ["higher_is_better"],
            True,
        ),
        tool(
            leakage.check,
            "check_leakage",
            "Count test examples copied into training data. Reads .jsonl, .json, .csv, .tsv, .txt.",
            {
                "train_path": PATH,
                "test_path": PATH,
                "field": d(NAME, "Text column or key"),
                "train_field": d(NAME, "If different"),
                "ngram": d({**COUNT, "minimum": 3, "maximum": 50}, "Default 8 words"),
                "threshold": d({**N, "exclusiveMinimum": 0, "maximum": 1}, "Default 0.6"),
                "max_examples": d({**COUNT, "maximum": 50}, "Default 3"),
            },
            ["train_path", "test_path"],
            True,
        ),
    ]
)

_LIMITS = {"maxLength", "maxItems", "minimum", "maximum", "exclusiveMinimum", "additionalProperties"}


def _advertised(value):
    """Leave size limits out of what Claude reads. validate.check() still enforces them."""
    if isinstance(value, dict):
        return {k: _advertised(v) for k, v in value.items() if k not in _LIMITS}
    return [_advertised(v) for v in value] if isinstance(value, list) else value


def handle(msg):
    """Answer one MCP request."""
    method, params = msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        want = params.get("protocolVersion")
        return {
            "protocolVersion": want if want in VERSIONS else VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "luckproof", "version": VERSION},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [_advertised(spec) for _, spec in TOOLS.values()]}
    if method == "tools/call":
        try:
            if params.get("name") not in TOOLS:
                raise ValueError(f"Unknown tool: {params.get('name')}")
            fn, spec = TOOLS[params["name"]]
            args = params.get("arguments") or {}
            validate.check(spec["inputSchema"], args)
            result, bad = json.dumps(fn(**args), separators=(",", ":"), ensure_ascii=False), False
        except Exception as e:  # reported to the model so that it can correct the call
            result, bad = str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}", True
        return {"content": [{"type": "text", "text": result}], "isError": bad}
    raise LookupError(method)


def _reject_constant(name):
    raise ValueError(f"{name} is not valid JSON.")


def main():
    """Read one JSON message per line until the input closes."""
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    for line in sys.stdin:
        if not line.strip():
            continue
        msg_id = None
        try:
            msg = json.loads(line, parse_constant=_reject_constant)
            if not isinstance(msg, dict):
                raise ValueError("Expected a JSON object.")
            if "id" not in msg:
                continue
            msg_id = msg["id"]
            reply = {"result": handle(msg)}
        except LookupError as e:
            reply = {"error": {"code": -32601, "message": f"Method not found: {e}"}}
        except Exception as e:
            reply = {"error": {"code": -32700 if msg_id is None else -32603, "message": str(e)}}
        print(json.dumps({"jsonrpc": "2.0", "id": msg_id, **reply}), flush=True)  # ASCII, so odd characters are safe


if __name__ == "__main__":
    main()
