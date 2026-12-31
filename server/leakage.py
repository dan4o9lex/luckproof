"""Find test examples that also appear in training data."""

import csv
import json
import os
import re
from collections import Counter, defaultdict

MAX_TEST_BYTES = 200 * 1024**2  # indexed in memory
MAX_TRAIN_BYTES = 5 * 1024**3  # read one row at a time, except .json
MAX_CELL = 10 * 1024**2
_WORD = re.compile(r"\w+", re.UNICODE)


# ---- Reading files ----------------------------------------------------------


def _json_lines(f):
    for i, line in enumerate(f, 1):
        if line.strip():
            try:
                yield i, json.loads(line)
            except ValueError:
                raise ValueError(f"Line {i} of {os.path.basename(f.name)} is not valid JSON.") from None


def _json_list(f):
    data = json.load(f)
    if not isinstance(data, list):
        raise ValueError("A .json file must contain a list of records.")
    yield from enumerate(data, 1)


def _delimited(f, delimiter):
    csv.field_size_limit(MAX_CELL)
    yield from enumerate(csv.DictReader(f, delimiter=delimiter), 1)


_READERS = {
    ".txt": lambda f: ((i, line) for i, line in enumerate(f, 1) if line.strip()),
    ".jsonl": _json_lines,
    ".json": _json_list,
    ".csv": lambda f: _delimited(f, ","),
    ".tsv": lambda f: _delimited(f, "\t"),
}


def _checked_path(path, max_bytes):
    """Resolve links first, so the file type and size checks apply to the real file."""
    path = os.path.realpath(os.path.expanduser(path))
    ext = os.path.splitext(path)[1].lower()
    if ext not in _READERS:
        raise ValueError(f"Unsupported file type '{ext}'. Use .jsonl, .json, .csv, .tsv or .txt.")
    if not os.path.isfile(path):
        raise ValueError(f"Not a file: {path}")
    limit = min(max_bytes, MAX_TEST_BYTES) if ext == ".json" else max_bytes
    if os.path.getsize(path) > limit:
        raise ValueError(f"{os.path.basename(path)} is over the {limit // 1024**2} MB limit. Split it or use .jsonl.")
    return path, ext


def _text(row, field):
    if isinstance(row, str):
        return row
    value = row.get(field) if isinstance(row, dict) else None
    if value is None or isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _read_words(path, field, max_bytes):
    """Yield (row number, text, words) for every row. Words are empty when there is no text."""
    path, ext = _checked_path(path, max_bytes)
    if ext != ".txt" and not field:
        raise ValueError("Pass `field`: the column or key that holds the text.")
    with open(path, encoding="utf-8-sig", newline="") as f:
        for number, row in _READERS[ext](f):
            text = _text(row, field)
            yield number, text, _WORD.findall(text.lower()) if text else []


# ---- Matching ---------------------------------------------------------------


def _chunks(words, size):
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


class _TestIndex:
    """Test rows, looked up by full text or by chunk of words."""

    def __init__(self, path, field, size):
        self.size, self.skipped, self.short = size, 0, 0
        self.preview, self.totals = {}, {}
        self.by_text, self.by_chunk = defaultdict(list), defaultdict(list)
        for row, text, words in _read_words(path, field, MAX_TEST_BYTES):
            if words:
                self._add(row, text, words)
            else:
                self.skipped += 1
        if not self.preview:
            raise ValueError("No readable text in the test file. Check `field`.")

    def _add(self, row, text, words):
        chunks = _chunks(words, self.size)
        self.preview[row] = " ".join(text.split())[:80]
        self.totals[row] = len(chunks)
        self.short += not chunks
        self.by_text[" ".join(words)].append(row)
        for chunk in chunks:
            self.by_chunk[chunk].append(row)

    def matches(self, words, threshold):
        """Yield (test row, kind, overlap) for one training row."""
        exact = self.by_text.get(" ".join(words), ())
        for row in exact:
            yield row, "exact", 1.0
        shared = Counter()
        for chunk in _chunks(words, self.size):
            shared.update(self.by_chunk.get(chunk, ()))
        for row, count in shared.items():
            if row not in exact and count / self.totals[row] >= threshold:
                yield row, "near", count / self.totals[row]


def _notes(index, skipped_train, near):
    notes = ["Finds copied or lightly edited text only. Paraphrases and translations are not detected."]
    if index.short:
        notes.append(
            f"{index.short} test examples have under {index.size} words, so only exact matches were checked for them."
        )
    if index.skipped or skipped_train:
        notes.append(f"Skipped rows with no text: {index.skipped} test, {skipped_train} training.")
    if near:
        notes.append("Near matches can come from shared prompt templates. Read the examples before concluding.")
    return notes


def check(train_path, test_path, field=None, train_field=None, ngram=8, threshold=0.6, max_examples=3):
    """Report test rows that appear, exactly or nearly, in the training file."""
    index = _TestIndex(test_path, field, ngram)
    best, trained, skipped = {}, 0, 0
    for train_row, _, words in _read_words(train_path, train_field or field, MAX_TRAIN_BYTES):
        if not words:
            skipped += 1
            continue
        trained += 1
        for row, kind, overlap in index.matches(words, threshold):
            rank = (kind == "exact", overlap)
            if row not in best or rank > best[row][0]:
                best[row] = (rank, kind, train_row)
    if not trained:
        raise ValueError("No readable text in the training file. Check `field` or `train_field`.")

    exact = sum(kind == "exact" for _, kind, _ in best.values())
    ranked = sorted(best.items(), key=lambda item: (not item[1][0][0], -item[1][0][1], item[0]))
    return {
        "test_examples": len(index.preview),
        "training_examples": trained,
        "exact_matches": exact,
        "near_matches": len(best) - exact,
        "overlap_share": round(len(best) / len(index.preview), 4),
        "examples": [
            {
                "test_row": row,
                "train_row": train_row,
                "kind": kind,
                "overlap": round(rank[1], 3),
                "test_text": index.preview[row],
            }
            for row, (rank, kind, train_row) in ranked[:max_examples]
        ],
        "notes": _notes(index, skipped, len(best) - exact),
    }
