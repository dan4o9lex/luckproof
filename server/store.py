"""Experiment log: a private SQLite file on this computer."""

import datetime
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from statistics import fmean, stdev

STATUSES = ("completed", "failed", "abandoned")


SCHEMA_VERSION = 1
MAX_CONFIG = 20_000
MAX_NOTE = 160  # longer notes and configs are shortened in summaries
MAX_REPLY = 30_000  # characters of run detail returned by one search
SCHEMA = """CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
    experiment TEXT NOT NULL COLLATE NOCASE, variant TEXT NOT NULL COLLATE NOCASE,
    metric TEXT COLLATE NOCASE, score REAL, seed TEXT, eval_set TEXT COLLATE NOCASE,
    status TEXT NOT NULL, hypothesis TEXT, config TEXT NOT NULL, notes TEXT, void_reason TEXT)"""


def fold(text):
    """Comparison key: ignores case and outer spaces, in any language."""
    return (text or "").strip().casefold()


def _db_path():
    """Path of the log, created on first use and readable by this user only."""
    path = os.path.expanduser(os.environ.get("LUCKPROOF_DB") or "~/.luckproof/runs.db")
    old = os.path.expanduser("~/.result-skeptic/runs.db")  # the plugin's name before 0.4.0
    if not os.environ.get("LUCKPROOF_DB") and not os.path.exists(path) and os.path.exists(old):
        return old
    folder = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(folder):
        os.makedirs(folder, mode=0o700)
    if not os.path.exists(path):
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    return path


@contextmanager
def database():
    """Open the log, commit on success, and always close it."""
    path = _db_path()
    db = sqlite3.connect(path, timeout=15)
    try:
        db.row_factory = sqlite3.Row
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise ValueError("This log was written by a newer version of Luckproof. Update the plugin.")
        db.execute(SCHEMA)
        db.execute("CREATE INDEX IF NOT EXISTS runs_by_experiment ON runs (experiment)")
        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        db.create_function("fold", 1, fold, deterministic=True)
        with db:
            yield db
    except sqlite3.DatabaseError as e:
        raise ValueError(f"Can't use the experiment log at {path}: {e}") from None
    finally:
        db.close()


def _row(r):
    """A run as plain data, without its empty fields."""
    d = {k: r[k] for k in r.keys() if r[k] is not None}  # noqa: SIM118 (iterating a Row gives values)
    d["config"] = json.loads(r["config"])
    return d


def log_run(
    experiment,
    variant,
    metric=None,
    scores=None,
    seeds=None,
    eval_set=None,
    status="completed",
    hypothesis=None,
    config=None,
    notes=None,
):
    """Save one variant's runs together, or none of them, and warn about gaps that weaken later checks."""
    if not experiment.strip() or not variant.strip():
        raise ValueError("experiment and variant cannot be empty.")
    if status == "completed" and (not scores or not fold(metric)):
        raise ValueError("Completed runs need both metric and scores.")
    if scores and seeds and len(scores) != len(seeds):
        raise ValueError("Give one seed per score, in the same order.")
    settings = json.dumps(config or {}, sort_keys=True)
    if len(settings) > MAX_CONFIG:
        raise ValueError(
            f"config is over {MAX_CONFIG:,} characters. Store large files elsewhere and log a version name."
        )
    count = len(scores or seeds or [None])
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    ids = []
    with database() as db:
        for score, seed in zip(scores or [None] * count, seeds or [None] * count):
            cur = db.execute(
                "INSERT INTO runs (created_at,experiment,variant,metric,score,seed,eval_set,status,hypothesis,"
                "config,notes) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    now,
                    experiment.strip(),
                    variant.strip(),
                    metric,
                    score,
                    None if seed is None else str(seed),
                    eval_set,
                    status,
                    hypothesis,
                    settings,
                    notes,
                ),
            )
            ids.append(cur.lastrowid)
    out = {"saved": _id_range(ids)}
    gaps = [n for n, v in (("seeds", seeds), ("eval_set", eval_set), ("config", config)) if not v]
    if status == "completed" and gaps:
        out["missing"] = gaps
    return out


def void_run(run_id, reason):
    """Exclude a mistaken run but keep it, with the reason, on record."""
    if not reason.strip():
        raise ValueError("Give a reason.")
    with database() as db:
        n = db.execute("UPDATE runs SET void_reason=? WHERE id=?", (reason, run_id)).rowcount
    if not n:
        raise ValueError(f"No run with id {run_id}.")
    return {"voided": run_id}


def _id_range(ids):
    """Short label for run ids: '3-7' when they are consecutive, '3,9' when not."""
    ids = sorted(ids)
    if len(ids) > 1 and ids[-1] - ids[0] == len(ids) - 1:
        return f"{ids[0]}-{ids[-1]}"
    return ",".join(map(str, ids))


def _clip(text):
    return text if not text or len(text) <= MAX_NOTE else text[:MAX_NOTE] + "..."


def _search(query, experiment, status):
    """Matching rows: best keyword match first, then newest."""
    sql, args = "SELECT * FROM runs WHERE 1=1", []
    if experiment:
        sql, args = sql + " AND fold(experiment)=fold(?)", args + [experiment]
    if status:
        sql, args = sql + " AND status=?", args + [status]
    with database() as db:
        rows = db.execute(sql + " ORDER BY id DESC", args).fetchall()
    terms = set(re.findall(r"\w+", (query or "").casefold()))
    if not terms:
        return rows
    fields = ("experiment", "variant", "metric", "eval_set", "hypothesis", "config", "notes")
    scored = []
    for r in rows:
        text = " ".join(str(r[k]) for k in fields if r[k]).casefold()
        hits = sum(t in text for t in terms)
        if hits:
            scored.append((hits, r))
    return [r for _, r in sorted(scored, key=lambda x: -x[0])]


def _summarize(rows):
    """One line for a group of runs. Empty and routine fields are left out."""
    latest, scores = rows[0], [r["score"] for r in rows if r["score"] is not None]
    config = latest["config"] if latest["config"] != "{}" else None
    if config and len(config) > MAX_NOTE:
        config = "long, see detail"
    line = {
        "experiment": latest["experiment"],
        "variant": latest["variant"],
        "ids": _id_range(r["id"] for r in rows),
        "metric": latest["metric"],
        "eval_set": latest["eval_set"],
        "status": "voided" if latest["void_reason"] else latest["status"],
        "n": len(rows),
        "mean": float(f"{fmean(scores):.6g}") if scores else None,
        "sd": float(f"{stdev(scores):.3g}") if len(scores) > 1 else None,
        "config": json.loads(config) if config and config[0] == "{" else config,
        "hypothesis": _clip(latest["hypothesis"]),
        "notes": _clip(next((r["notes"] for r in rows if r["notes"]), None)),
        "void_reason": _clip(latest["void_reason"]),
    }
    if line["status"] == "completed":
        del line["status"]
    return {k: v for k, v in line.items() if v is not None}


def _hoist(lines):
    """Move fields that every line shares into one place, so they are sent once."""
    if len(lines) < 2:
        return {"runs": lines}
    shared = {k: v for k, v in lines[0].items() if all(k in x and x[k] == v for x in lines)}
    rest = [{k: v for k, v in x.items() if k not in shared} for x in lines]
    return {"all": shared, "runs": rest} if shared else {"runs": lines}


def _full_runs(rows, limit):
    shown, size = [], 0
    for r in rows[:limit]:
        run = _row(r)
        size += len(json.dumps(run))
        if shown and size > MAX_REPLY:
            break
        shown.append(run)
    return shown


def search_runs(query=None, experiment=None, status=None, limit=10, detail=False):
    """Find past runs. Gives one line per variant, or every run in full with detail."""
    rows = _search(query, experiment, status)
    if detail:
        shown = _full_runs(rows, limit)
        return {"runs": shown, **({"more": len(rows) - len(shown)} if len(rows) > len(shown) else {})}
    groups = {}
    for r in rows:
        key = tuple(fold(r[k]) for k in ("experiment", "variant", "metric", "eval_set", "status", "void_reason"))
        groups.setdefault(key, []).append(r)
    out = _hoist([_summarize(g) for g in list(groups.values())[:limit]])
    if len(groups) > limit:
        out["more"] = len(groups) - limit
    return out


def experiment_runs(experiment):
    """Every run of one experiment, including failed and voided ones."""
    with database() as db:
        return db.execute("SELECT * FROM runs WHERE fold(experiment)=fold(?)", (experiment,)).fetchall()
