"""Keep infoboxes out of the model's hands.

An infobox parameter is not prose: ``|jurisdiction = കേരളത്തിലെ`` may be
grammatically odd on its own, yet the template concatenates it into
"കേരളത്തിലെ 5-ആം മന്ത്രിസഭ", and "correcting" it to കേരളം breaks the rendered
caption. So the bot never edits infoboxes at all:

1. ``freeze()`` replaces every top-level infobox-type template with a
   placeholder tag ``<frozen-infobox id="N"/>`` before the text is sent to the
   model. The model cannot change what it never sees.
2. ``thaw()`` puts the original wikitext back, byte for byte, and refuses the
   edit if any placeholder was dropped, duplicated or altered.
3. ``find()`` is also used by checks.py to confirm mechanically that the
   infoboxes in the proposed edit are identical to the originals.

"Infobox-type" means the template name starts with Infobox / വിവരപ്പെട്ടി /
ഇൻഫോബോക്സ് or ends in "box" (Taxobox, Speciesbox, Geobox, Chembox, Drugbox,
Navbox …) — the templates whose parameters are rendered as data, not read as
sentences.
"""

import re

PLACEHOLDER_RE = re.compile(r'<frozen-infobox id="(\d+)"\s*/>')

_NAME_RE = re.compile(
    r"^(infobox|വിവരപ്പെട്ടി|ഇൻഫോബോക്സ്)|box$",
)


class FrozenMismatch(Exception):
    """The model dropped, duplicated or altered an infobox placeholder."""


def _placeholder(n: int) -> str:
    return f'<frozen-infobox id="{n}"/>'


def is_infobox(name: str) -> bool:
    name = name.strip().replace("_", " ").lower()
    # "Infobox person", "Infobox3cols", "വിവരപ്പെട്ടി വ്യക്തി", "Automatic taxobox"
    first_word = name.split(" ", 1)[0]
    return bool(_NAME_RE.search(first_word) or _NAME_RE.search(name))


def _templates(text: str):
    """Yield (start, end, name) for every top-level {{template}} in text.

    Braces are matched by depth, so {{Cite web}} inside an infobox parameter
    belongs to the infobox. An unbalanced opening is ignored.
    """
    i, n = 0, len(text)
    while i < n:
        start = text.find("{{", i)
        if start == -1:
            return
        depth, j = 0, start
        end = -1
        while j < n - 1:
            pair = text[j : j + 2]
            if pair == "{{":
                depth += 1
                j += 2
            elif pair == "}}":
                depth -= 1
                j += 2
                if depth == 0:
                    end = j
                    break
            else:
                j += 1
        if end == -1:
            return
        body = text[start + 2 : end - 2]
        name = re.split(r"[|\n]", body, 1)[0].strip()
        yield start, end, name
        i = end


def find(text: str) -> list[str]:
    """The wikitext of every top-level infobox in text, in order."""
    return [text[s:e] for s, e, name in _templates(text) if is_infobox(name)]


def freeze(text: str) -> tuple[str, list[str]]:
    """Replace each infobox with a placeholder. Returns (text, infoboxes)."""
    boxes: list[str] = []
    out: list[str] = []
    pos = 0
    for s, e, name in _templates(text):
        if not is_infobox(name):
            continue
        out.append(text[pos:s])
        boxes.append(text[s:e])
        out.append(_placeholder(len(boxes)))
        pos = e
    out.append(text[pos:])
    return "".join(out), boxes


def thaw(text: str, boxes: list[str]) -> str:
    """Put the frozen infoboxes back; raise FrozenMismatch if any is missing."""
    if not boxes:
        return text
    found = [int(m.group(1)) for m in PLACEHOLDER_RE.finditer(text)]
    expected = list(range(1, len(boxes) + 1))
    if sorted(found) != expected:
        raise FrozenMismatch(
            f"model returned infobox placeholders {found}, expected {expected} "
            "— edit discarded"
        )
    text = PLACEHOLDER_RE.sub(lambda m: boxes[int(m.group(1)) - 1], text)
    # Batch 31: the model once echoed the marker a second time as a template,
    # {{frozen-infobox id="1"}}, above the real tag. Any marker text left after
    # substitution means the model invented or mangled one — refuse the edit.
    if "frozen-infobox" in text:
        raise FrozenMismatch(
            "model output still mentions frozen-infobox after restoring the "
            "infoboxes (an invented or mangled marker) — edit discarded"
        )
    return text


# Any trace of a marker, well-formed or mangled ({{frozen-infobox id="1"}}, etc.)
_ANY_MARKER_RE = re.compile(r'(?:<|\{\{)\s*frozen-infobox[^>}]*(?:/?>|\}\})')


def repair(old: str, new: str) -> str:
    """Put the infobox placeholders of `old` back into the model output `new`.

    The model sometimes drops, duplicates or mangles a placeholder while the rest
    of its edit is fine. Rather than discard the whole edit, remove every marker
    from `new` and re-insert each placeholder at the line where it stood in `old`,
    found by aligning the lines of both texts. Only placeholders that start a line
    in `old` can be placed this way; for one in the middle of a line this raises
    FrozenMismatch (edit discarded, as before). The caller still runs thaw() and
    every normal check on the result.
    """
    import difflib
    # a line that held only a marker goes entirely; a marker inside a line is cut out
    new_clean = "".join(l for l in new.splitlines(keepends=True)
                        if not (_ANY_MARKER_RE.search(l) and not _ANY_MARKER_RE.sub("", l).strip()))
    new_clean = _ANY_MARKER_RE.sub("", new_clean)
    old_lines = old.splitlines(keepends=True)
    # old text without markers, remembering where each marker was
    marks = []                       # (line index in old_clean, placeholder, own_line)
    old_clean_lines = []
    for line in old_lines:
        ph = PLACEHOLDER_RE.findall(line)
        if not ph:
            old_clean_lines.append(line)
            continue
        if not line.lstrip().startswith("<frozen-infobox") or len(ph) > 1:
            raise FrozenMismatch("infobox placeholder sits inside a line — cannot restore it safely; edit discarded")
        rest = PLACEHOLDER_RE.sub("", line, count=1)
        own = not rest.strip()
        marks.append((len(old_clean_lines), _placeholder(int(ph[0])), own,
                      line[:len(line) - len(line.lstrip())]))
        if not own:
            old_clean_lines.append(rest)
    new_lines = new_clean.splitlines(keepends=True)
    sm = difflib.SequenceMatcher(None, old_clean_lines, new_lines, autojunk=False)
    ops = sm.get_opcodes()

    def to_new(i):
        for tag, i1, i2, j1, j2 in ops:
            if i1 <= i < i2 or (i == i2 == i1):
                return j1 + (i - i1) if tag == "equal" else j1
        return len(new_lines)

    inserts = {}
    for i, ph, own, indent in marks:
        inserts.setdefault(to_new(i), []).append((ph, own, indent))
    out = []
    for j in range(len(new_lines) + 1):
        for ph, own, indent in inserts.get(j, []):
            if own:
                out.append(indent + ph + "\n")
            elif j < len(new_lines):
                new_lines[j] = indent + ph + new_lines[j].lstrip()
            else:
                out.append(indent + ph)
        if j < len(new_lines):
            out.append(new_lines[j])
    fixed = "".join(out)
    if sorted(PLACEHOLDER_RE.findall(fixed)) != sorted(PLACEHOLDER_RE.findall(old)):
        raise FrozenMismatch("could not restore the infobox placeholders — edit discarded")
    return fixed
