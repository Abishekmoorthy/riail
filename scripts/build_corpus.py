"""Turn local copies of the three regulations into data/corpus.json.

Usage: python scripts/build_corpus.py GDPR_REPO DORA_REPO AI_ACT_REPO
(see README, "Where the legal text comes from"). One record = one citable passage.
"""
import json
import re
import sys
from pathlib import Path

LONG = 220  # words; longer paragraphs are split at their (a), (b), (c) points
CELEX = {"GDPR": "32016R0679", "DORA": "32022R2554", "AI Act": "32024R1689"}


def clean(text):
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)  # wiki links
    return re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s+", " ", text)).strip()


def split_points(text):
    """Return (intro, [(letter, text)]) by walking (a), (b), (c)... in order."""
    cuts, pos = [], 0
    for letter in "abcdefghijklmnopqrstuvwxyz":
        m = re.compile(rf"(?<=[:;.])\s*(?:and |or )?\({letter}\)\s").search(text, pos)
        if not m:
            break
        cuts.append((letter, m.start(), m.end()))
        pos = m.end()
    if len(cuts) < 2:
        return text, []
    ends = [c[1] for c in cuts[1:]] + [len(text)]
    return text[: cuts[0][1]], [(c[0], text[c[2]: e].strip()) for c, e in zip(cuts, ends)]


def passages(reg, article, title, paragraphs):
    """paragraphs: list of (number or None, text)"""
    base = f"https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:{CELEX[reg]}"
    label = str(article)
    head = label if label.startswith("Annex") else f"Article {label}"
    for number, text in paragraphs:
        text = clean(text)
        if not text:
            continue
        ref = head + (f"({number})" if number else "")
        rows = [(ref, "", text)]
        if len(text.split()) > LONG:
            intro, points = split_points(text)
            if points:
                rows = [(f"{ref}({p})", intro, body) for p, body in points]
        for r, intro, body in rows:
            yield {"id": f"{reg} {r}", "regulation": reg, "article": label, "ref": r,
                   "title": title, "intro": intro, "text": body, "url": base}


def definitions(text):
    """Split a definitions article into one passage per defined term."""
    parts = re.split(r"\((\d+)\)\s*(?=‘)", text)
    return [(n, body) for n, body in zip(parts[1::2], parts[2::2])]


def numbered(text):
    parts = re.split(r"(?m)^(\d+)\.\s+", text)
    out = [(None, parts[0])]
    return out + list(zip(parts[1::2], parts[2::2]))


def gdpr(root):
    for n in range(1, 100):
        folder = root / f"data/v1/articles/art-{n}"
        title = json.loads((folder / "art.json").read_text("utf-8"))["title"]
        files = sorted(folder.glob("para-*.json"), key=lambda p: int(p.stem.split("-")[1]))
        paras = [json.loads(f.read_text("utf-8")) for f in files]
        rows = [(p["number"] if len(paras) > 1 else None, " ".join(p["texts"])) for p in paras]
        yield from passages("GDPR", n, title, definitions(rows[0][1]) if n == 4 else rows)


def dora(root):
    for n in range(1, 65):
        raw = (root / f"DORA-Vault/01 Articles/Article {n}.md").read_text("utf-8")
        title = re.search(r"(?m)^# Article \d+ — (.*)$", raw).group(1)
        body = raw.split("\n## References")[0]
        body = re.split(r"(?m)^Part of .*$", body, maxsplit=1)[1]
        body = re.sub(r"(?m)^>.*$", "", body)
        yield from passages("DORA", n, title, definitions(clean(body)) if n == 3 else numbered(body))


def ai_act(root):
    load = lambda name: next(v for v in json.loads((root / f"data/en/{name}.json").read_text("utf-8")).values()
                             if isinstance(v, list))
    for a in load("articles"):
        n = a["article_number"]
        body = a["body"].split("This Regulation shall be binding in its entirety")[0]
        yield from passages("AI Act", n, a["title"], definitions(clean(body)) if n == 3 else numbered(body))
    for a in load("annexes"):
        if a["annex_number"] == 3 and a["section_number"]:
            body = re.sub(r"^\d+\.\s*", "", a["body"].strip())
            yield from passages("AI Act", "Annex III", "High-risk AI systems: " + a["title"],
                                [(a["section_number"], body)])


if __name__ == "__main__":
    roots = [Path(p) for p in sys.argv[1:4]]
    rows = [r for build, root in zip((gdpr, dora, ai_act), roots) for r in build(root)]
    out = Path(__file__).parent.parent / "data/corpus.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=0), "utf-8")
    print(len(rows), "passages")
