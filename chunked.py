"""Clean up articles that are too long for one model call, part by part.

Until batch 58 every article over config.CHUNK_THRESHOLD characters was
skipped as "too-large" (31 articles over the whole worklist). Those are mostly
long lists and long topic articles. Sending one in a single call risks the
model running out of output room or quietly dropping parts of it, so instead:

1. ``split_sections()`` (since batch 65) gives one part per top-level
   section; a section over CHUNK_CHARS is cut further by ``split()``, which cuts the (infobox-frozen) wikitext into parts of at most about
   CHUNK_CHARS characters, only at safe line boundaries — never inside a
   template, <ref>, or comment. It prefers section headings, then blank lines,
   and only inside a huge table falls back to table-row boundaries ("|-").
   Joining the parts gives back the original text byte for byte.
2. Each part goes through the same two passes as a normal article — cleanup,
   then independent verification — with a note that it is one part of a
   longer article and may start or end in the middle of a table or list.
3. Per-part mechanical checks: infobox placeholders and table markup lines
   ({|, |-, |}) must be unchanged in every part. The caller still runs the
   whole-article checks (checks.compare) on the reassembled text.
4. The article's verdict is "ok" only if every changed part's verdict is ok;
   issues and fact issues from all parts are combined.

Each finished part is cached under <work>/chunks/<stem>/, keyed by a hash of
the part text and model, so a retry after an error does not redo finished
parts.
"""

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import config
import infobox
import llm
import prompts

CHUNK_CHARS = 25_000      # target maximum size of one part
PART_WORKERS = 3          # parts of one article processed in parallel

_HEADING_RE = re.compile(r"^(={2,6})[^=].*\1\s*$")
_REF_OPEN_RE = re.compile(r"<ref(?:\s[^>]*)?(?<!/)>", re.IGNORECASE)
_REF_CLOSE_RE = re.compile(r"</ref\s*>", re.IGNORECASE)

PART_NOTE_CLEANUP = """

LONG ARTICLE — YOU ARE GIVEN ONE PART:
This article is too long for one pass, so it is processed in parts. The text
inside <wikitext> is part {i} of {n}. Correct ONLY this part and return ONLY
this part, complete, from its first line to its last line. The part may begin
or end in the middle of a section, list or table: keep every line of wiki
markup exactly where it is, and never open, close, complete or add anything
that continues outside this part (no extra "|}}", "}}}}", headings or text).
The no-changes marker, if you use it, applies to this part only.
"""

PART_NOTE_VERIFY = """

LONG ARTICLE — YOU ARE GIVEN ONE PART:
The OLD and NEW texts are part {i} of {n} of a long article. Judge only this
part. It may begin or end in the middle of a table, list or section — that is
expected and is not an error.
"""


class PartMismatch(llm.LLMError):
    """A part came back with its structure changed (treated like an error)."""


# --- splitting -------------------------------------------------------------

def _break_points(text):
    """Return [(offset, priority)] of line starts where a cut is safe.

    priority 3 = section heading, 2 = blank line, 1 = table row ("|-").
    A cut is safe only outside templates, <ref>…</ref> and comments; at
    priority 2 and 3 also outside tables.
    """
    points = []
    tmpl = table = ref = 0
    comment = False
    pos = 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if pos and tmpl <= 0 and ref <= 0 and not comment:
            if table <= 0 and _HEADING_RE.match(stripped):
                points.append((pos, 3))
            elif table <= 0 and not stripped:
                points.append((pos, 2))
            elif table > 0 and stripped.startswith("|-"):
                points.append((pos, 1))
        # update nesting state with this line
        body = line
        if comment:
            end = body.find("-->")
            if end == -1:
                pos += len(line)
                continue
            comment = False
            body = body[end + 3:]
        body = re.sub(r"<!--.*?-->", "", body)
        if "<!--" in body:
            comment = True
            body = body[:body.index("<!--")]
        tmpl += body.count("{{") - body.count("}}")
        if stripped.startswith("{|"):
            table += 1
        if stripped.startswith("|}"):
            table = max(table - 1, 0)
        # refs never nest, so walk the tags in order: an opening tag means "inside",
        # a closing one "outside". A malformed close (e.g. "</ref" without ">")
        # is then healed by the next <ref>, instead of blocking every later cut.
        for m in re.finditer(r"<ref(?:\s[^>]*)?(?<!/)>|</ref\s*>", body, re.IGNORECASE):
            ref = 0 if m.group(0).startswith("</") else 1
        pos += len(line)
    return points


def split(text, limit=CHUNK_CHARS):
    """Cut text into parts of about `limit` chars at safe line boundaries.

    ''.join(split(text)) == text always.
    """
    if len(text) <= limit:
        return [text]
    points = _break_points(text)
    parts, start = [], 0
    while len(text) - start > limit:
        window = [(p, pr) for p, pr in points
                  if start + limit * 0.3 < p <= start + limit]
        if window:
            best = max(pr for _, pr in window)
            cut = max(p for p, pr in window if pr == best)
        else:
            later = [p for p, _ in points if p > start + limit]
            if not later:
                break
            cut = later[0]
        parts.append(text[start:cut])
        start = cut
    parts.append(text[start:])
    # a tiny tail is not worth its own model call: fold it into the part before
    if len(parts) > 1 and len(parts[-1]) < limit * 0.15:
        parts[-2:] = [parts[-2] + parts[-1]]
    assert "".join(parts) == text
    return parts


MIN_SECTION_CHARS = 1_500  # a smaller section is merged into the one before it
_H2_RE = re.compile(r"^==[^=].*[^=]==\s*$")


def split_sections(text, limit=CHUNK_CHARS):
    """Cut text into one part per top-level section (== heading ==).

    The lead (text before the first heading) is its own part. Tiny sections
    are merged into the part before them; a section longer than `limit` is cut
    further with split(). Cuts happen only at safe points (_break_points), so
    a heading inside a template or table never starts a part.
    ''.join(split_sections(text)) == text always.
    """
    cuts = [p for p, pr in _break_points(text)
            if pr == 3 and _H2_RE.match(text[p:].split("\n", 1)[0].strip())]
    bounds = [0] + cuts + [len(text)]
    secs = [text[a:b] for a, b in zip(bounds, bounds[1:]) if b > a]
    merged = []
    for sec in secs:
        if merged and len(sec) < MIN_SECTION_CHARS:
            merged[-1] += sec
        else:
            merged.append(sec)
    parts = []
    for sec in merged:
        parts.extend(split(sec, limit) if len(sec) > limit else [sec])
    assert "".join(parts) == text
    return parts


# --- processing --------------------------------------------------------------

def _table_markup(text):
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith(("{|", "|}", "|-")):
            out.append(s[:2])
    return out


def _keep_edges(old, new):
    """Restore the part's own leading/trailing whitespace (it matters when
    the parts are joined back together)."""
    lead = old[:len(old) - len(old.lstrip())]
    trail = old[len(old.rstrip()):]
    return lead + new.strip() + trail


def _thaw_part(text, boxes):
    return infobox.PLACEHOLDER_RE.sub(lambda m: boxes[int(m.group(1)) - 1], text)


def _process_part(title, i, n, part, boxes, en_source, cache_dir):
    key = hashlib.sha1((config.CLI_MODEL + "\0" + part).encode("utf-8")).hexdigest()[:16]
    cache = cache_dir / f"{i:03d}-{key}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))

    raw = llm.complete(
        prompts.CLEANUP_SYSTEM + PART_NOTE_CLEANUP.format(i=i, n=n),
        prompts.cleanup_user(f"{title} (part {i} of {n})", part, en_source))
    if prompts.NO_CHANGES_MARKER in raw:
        new = part
    else:
        new = _keep_edges(part, llm.strip_fences(raw))
        if new.strip() == part.strip():
            new = part

    if new != part:
        old_ph = sorted(infobox.PLACEHOLDER_RE.findall(part))
        new_ph = sorted(infobox.PLACEHOLDER_RE.findall(new))
        if old_ph != new_ph or new.count("frozen-infobox") != part.count("frozen-infobox"):
            try:                      # put the placeholders back; keep the rest of the edit
                new = infobox.repair(part, new)
                old_ph, new_ph = sorted(infobox.PLACEHOLDER_RE.findall(part)), sorted(infobox.PLACEHOLDER_RE.findall(new))
            except infobox.FrozenMismatch:
                pass
        if old_ph != new_ph or new.count("frozen-infobox") != part.count("frozen-infobox"):
            raise PartMismatch(f"part {i}/{n}: infobox placeholders changed "
                               f"({old_ph} -> {new_ph}) — edit discarded")

    result = {"i": i, "changed": new != part, "new": new, "violations": []}
    if new != part:
        if _table_markup(new) != _table_markup(part):
            result["violations"].append(
                f"part {i}/{n}: table markup lines ({{|, |-, |}}) changed")
        verdict = llm.parse_json_verdict(llm.complete(
            prompts.VERIFY_SYSTEM + PART_NOTE_VERIFY.format(i=i, n=n),
            prompts.verify_user(f"{title} (part {i} of {n})",
                                _thaw_part(part, boxes), _thaw_part(new, boxes),
                                en_source)))
        result["verdict"] = verdict
    cache.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def process(title, frozen_old, boxes, en_source, cache_dir):
    """Run cleanup + verification part by part.

    Returns (new_frozen_text, verdict, extra_violations, n_parts).
    """
    parts = split_sections(frozen_old)
    n = len(parts)
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=PART_WORKERS) as pool:
        futures = [pool.submit(_process_part, title, i, n, p, boxes,
                               en_source, cache_dir)
                   for i, p in enumerate(parts, 1)]
        results = [f.result() for f in futures]   # re-raises a part's error

    new_frozen = "".join(r["new"] for r in results)
    verdict = {"ok": True, "issues": [], "fact_issues_for_humans": [],
               "parts": n}
    violations = []
    for r in results:
        violations.extend(r["violations"])
        v = r.get("verdict")
        if not v:
            continue
        if not v.get("ok"):
            verdict["ok"] = False
        verdict["issues"].extend(f"(part {r['i']}/{n}) {x}" for x in v.get("issues", []))
        verdict["fact_issues_for_humans"].extend(v.get("fact_issues_for_humans", []))
    return new_frozen, verdict, violations, n
