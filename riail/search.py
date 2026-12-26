"""Keyword search (BM25) over the regulation passages, with plain-English synonyms.

No external service: results are repeatable, free, and every score can be explained.
"""
import json
import math
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import snowballstemmer

DATA = Path(__file__).parent.parent / "data"
K1, B = 1.4, 0.6
TITLE_WEIGHT = 2      # a word in the article title counts this many times
SYNONYM_WEIGHT = 0.55  # a synonym match is worth less than the user's own word
DEFINITION_BOOST = 2.5  # "what is X?" should find the article that defines X
TIME_BOOST = 1.3        # "how long do we have?" should prefer text with a time limit
MIN_COVERAGE = 0.55   # share of the question's meaning that must be found, or we refuse
MIN_COVERAGE_NAMED = 0.35  # lower bar when the question names one of the regulations

NAMES = [("GDPR", r"\bgdpr\b"), ("DORA", r"\bdora\b"), ("AI Act", r"\b(?:eu )?ai act\b")]

STOP = set("""a an the and or of to in on at by for with from as is are was were be been do does did have has
had it its this that these those we our us i my me you your they their he she his her him what when where who
whom which why how can could should would may might must shall will if then than so not no any some there about
into out up over under after before between need needs want get got make tell say says also just much many long
soon quickly happen happens use used using against under eu law legal regulation rule rules act article
allowed required have someone anyone people talk talking break breaking apply applies company companies business
please ireland irish eu""".split())

# Everyday wording -> wording the regulations use.
SYNONYMS = {
    "hacked": "breach incident", "hack": "breach incident", "leak": "breach", "leaked": "breach",
    "cyberattack": "incident ict", "outage": "incident disruption", "report": "notify notification",
    "tell": "notify inform", "delete": "erasure erase", "deleted": "erasure erase", "deletion": "erasure",
    "remove": "erasure", "forgotten": "erasure", "copy": "access copy", "fine": "fines penalties administrative infringement",
    "fined": "fines penalties", "penalty": "fines penalties", "penalties": "fines", "kids": "child", "children": "child",
    "dpo": "data protection officer", "dpia": "data protection impact assessment", "supplier": "third-party provider",
    "suppliers": "third-party providers", "vendor": "third-party provider processor", "vendors": "third-party providers",
    "contract": "contractual", "contracts": "contractual arrangements", "outsource": "third-party contractual",
    "outsourcing": "third-party contractual", "bank": "financial entity credit institution",
    "banks": "financial entities credit institutions", "board": "management body", "directors": "management body",
    "staff": "employees personnel", "hiring": "recruitment", "hire": "recruitment", "cv": "recruitment candidates applications",
    "cvs": "recruitment candidates applications", "deepfake": "deep fake", "deepfakes": "deep fake",
    "chatbot": "interact directly natural persons", "chatbots": "interact directly natural persons",
    "training": "literacy training", "emotion": "emotions", "banned": "prohibited", "forbidden": "prohibited",
    "illegal": "prohibited", "backup": "backup restoration", "backups": "backup restoration",
    "pentest": "penetration testing", "pentesting": "penetration testing", "hackers": "threat-led penetration",
    "customer": "client data subject", "customers": "clients data subjects", "computer": "ict", "it": "ict",
    "abroad": "third country transfer", "usa": "third country transfer", "america": "third country transfer",
    "marketing": "direct marketing", "wrong": "inaccurate rectification", "incorrect": "inaccurate rectification",
    "correct": "rectification", "move": "portability transmit", "port": "portability", "encrypt": "encryption",
    "exit": "exit termination", "register": "register information", "compensation": "compensation damage",
}
_stem = snowballstemmer.stemmer("english")


@lru_cache(maxsize=50_000)
def stem(word):
    return _stem.stemWord(word)


def words(text):
    return re.findall(r"[a-z]+|\d+", text.lower().replace("’", "'"))


def tokens(text):
    return [stem(w) for w in words(text) if w not in STOP]


ASKS_TIME = re.compile(r"\b(how (long|soon|quickly|fast)|by when|deadline|time limit)\b", re.I)
HAS_TIME = re.compile(r"\b(\d+|one|two|three|six|four) (hours?|days?|weeks?|months?|years?)\b", re.I)


def named_regulation(question):
    """Return (regulation or None, question without the name). Two names = no filter."""
    hits = [(reg, pat) for reg, pat in NAMES if re.search(pat, question, re.I)]
    for _, pat in hits:
        question = re.sub(pat, " ", question, flags=re.I)
    return (hits[0][0] if len(hits) == 1 else None), question


def asked_term(question):
    m = re.match(r"\s*(?:what (?:is|are|does)|define|meaning of)\s+(?:an? |the )?(.+?)(?: mean)?\s*\??\s*$", question, re.I)
    return " ".join(tokens(m.group(1))) if m else ""


class Index:
    def __init__(self, passages, notes=()):
        self.passages, self.notes = passages, list(notes)
        self.postings, self.length = defaultdict(list), []
        for i, p in enumerate(passages):
            tf = Counter(tokens(p["text"]))
            for t in tokens(p["title"]):
                tf[t] += TITLE_WEIGHT
            for t in set(tokens(p["intro"])):
                tf[t] += 1
            self.length.append(sum(tf.values()))
            for t, n in tf.items():
                self.postings[t].append((i, n))
        self.avg = sum(self.length) / len(self.length)

    @classmethod
    def load(cls):
        return cls(json.loads((DATA / "corpus.json").read_text("utf-8")),
                   json.loads((DATA / "notes.json").read_text("utf-8")))

    def idf(self, term):
        n = len(self.postings.get(term, ()))
        return math.log(1 + (len(self.passages) - n + 0.5) / (n + 0.5))

    def expand(self, question):
        """[(stem, {stem or synonym: weight})] for each meaningful word."""
        concepts = {}
        for w in words(question):
            extra = SYNONYMS.get(w) or SYNONYMS.get(w.removesuffix("s"), "")
            if w in STOP and not extra or w == "it":
                continue
            alts = {t: SYNONYM_WEIGHT for t in tokens(extra)}
            alts[stem(w)] = 1.0
            concepts[stem(w)] = alts
        return concepts

    def search(self, question, regulation=None, limit=4):
        named, question = named_regulation(question)
        regulation = regulation or named
        concepts = self.expand(question)
        if not concepts and named:  # e.g. "Who does DORA apply to?"
            concepts = self.expand("scope")
        weights = {}
        for alts in concepts.values():
            for t, w in alts.items():
                weights[t] = max(w, weights.get(t, 0))
        scores = defaultdict(float)
        for t, w in weights.items():
            for i, n in self.postings.get(t, ()):
                if regulation and self.passages[i]["regulation"] != regulation:
                    continue
                norm = n + K1 * (1 - B + B * self.length[i] / self.avg)
                scores[i] += w * self.idf(t) * n * (K1 + 1) / norm
        term = asked_term(question)
        for i in list(scores):
            defined = re.match(r"‘([^’]+)’", self.passages[i]["text"])
            if term and defined and " ".join(tokens(defined.group(1))) == term:
                scores[i] *= DEFINITION_BOOST
            if ASKS_TIME.search(question) and HAS_TIME.search(self.passages[i]["text"]):
                scores[i] *= TIME_BOOST
        ranked = sorted(scores, key=lambda i: (-scores[i], i))

        # At most two passages per article, so one long article cannot fill the page.
        picked, per_article = [], Counter()
        for i in ranked:
            key = (self.passages[i]["regulation"], self.passages[i]["article"])
            if per_article[key] < 2:
                per_article[key] += 1
                picked.append(i)
            if len(picked) == limit:
                break
        results = [dict(self.passages[i], score=round(scores[i], 2),
                        highlight=self.best_sentence(self.passages[i]["text"], weights)) for i in picked]
        return results, self.coverage(concepts, results)

    def coverage(self, concepts, results):
        """IDF-weighted share of the question's words found in the best single passage."""
        total = sum(self.idf(s) for s in concepts)
        if not total:
            return 0.0
        best = 0.0
        for p in results:
            have = set(tokens(" ".join((p["title"], p["intro"], p["text"]))))
            best = max(best, sum(self.idf(s) for s, alts in concepts.items() if have & set(alts)))
        return round(best / total, 3)

    def best_sentence(self, text, weights):
        parts = re.split(r"(?<=[.;])\s+(?=[A-Z(])", text)
        return max(parts, key=lambda s: sum(w * self.idf(t) for t, w in weights.items() if t in set(tokens(s))))

    def notes_for(self, results):
        found = {(r["regulation"], r["article"]) for r in results}
        return [n for n in self.notes if any((n["regulation"], a) in found for a in n["articles"])]

    def ask(self, question, regulation=None):
        results, coverage = self.search(question, regulation)
        bar = MIN_COVERAGE_NAMED if named_regulation(question)[0] else MIN_COVERAGE
        answered = bool(results) and coverage >= bar
        return {"answered": answered, "coverage": coverage,
                "results": results if answered else [],
                "notes": self.notes_for(results[:2]) if answered else [],
                "amended": answered and any(r["regulation"] == "AI Act" for r in results)}
