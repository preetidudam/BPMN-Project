"""
Linguistic analysis: spaCy parsing with offset alignment and safe parse repair.

spaCy is imported and its model loaded lazily, exactly once per process, on the
first call to get_nlp().

Each sentence is parsed on its own. Every token of the parse is aligned to an exact
span of the ORIGINAL text (TokenView.span), or marked synthetic when it was inserted
by a repair and has no source text.

Parse repair
------------
The small English model sometimes reads a third-person verb as a plural noun
("The engineer diagnoses and fixes the issue" -> 'diagnoses' NNS). The repair:

1. Detects plural-noun tokens in a verb position (after a subject noun, or
   coordinated with a verb) that are followed by more words.
2. Rewrites only those tokens to an unambiguous verb form for parsing
   ('diagnoses' -> 'will diagnose'), keeping every other character.
3. Reparses the rewritten sentence and accepts the new parse only if ALL safety
   checks pass: the alignment is exact, the targets became verbs with the expected
   base form, every other token keeps its lemma, the subject is unchanged, nothing
   modal or negated was already attached, the sentence count is unchanged, and the
   parse improved.

Every attempt is recorded as a Repair (original text, rewritten text, reason, check
results, offset mapping). A rejected repair keeps the original parse and reports
UNPARSEABLE_CLAUSE; the engine never continues with a guessed parse.

The synthetic 'will' only makes the rewritten sentence grammatical for the parser;
it has no source span and must be ignored by tense/modality analysis.
"""

import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from engine.ir import Ambiguity, OffsetMapping, Repair, Span
from engine.preprocess import PreparedText, preprocess


MODEL_NAME = "en_core_web_sm"
FINITE_TAGS = ("VBZ", "VBP", "VBD", "MD")
_OBJECT_START_POS = ("DET", "NOUN", "PROPN", "ADJ", "PRON", "NUM")

_nlp = None
_load_count = 0
_lock = threading.Lock()


def get_nlp():
    """Returns the shared spaCy pipeline, loading it on first use only."""
    global _nlp, _load_count
    if _nlp is None:
        with _lock:
            if _nlp is None:
                import spacy
                _nlp = spacy.load(MODEL_NAME)
                _load_count += 1
    return _nlp


def model_load_count() -> int:
    return _load_count


# ---------------------------------------------------------------------------
# Parsed structures
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TokenView:
    """One parsed token, aligned to the original text."""
    i: int
    text: str
    lemma: str
    pos: str
    tag: str
    dep: str
    head: int
    span: Optional[Span]
    synthetic: bool = False


@dataclass
class ParsedSentence:
    index: int
    span: Span
    doc: Any  # spaCy Doc of the parsed sentence (original or repaired wording)
    tokens: Tuple[TokenView, ...]
    parse_source: str = "original"  # "original" | "repaired"
    repair: Optional[Repair] = None

    def span_of(self, token_indices) -> Optional[Span]:
        """Smallest original-text span covering the given tokens (synthetic tokens ignored)."""
        spans = [self.tokens[i].span for i in token_indices if self.tokens[i].span is not None]
        if not spans:
            return None
        start, end = min(s.start for s in spans), max(s.end for s in spans)
        original_text = self.span.text
        offset = self.span.start
        return Span(start=start, end=end, text=original_text[start - offset:end - offset])


@dataclass
class LinguisticAnalysis:
    prepared: PreparedText
    sentences: List[ParsedSentence] = field(default_factory=list)
    repairs: List[Repair] = field(default_factory=list)
    issues: List[Ambiguity] = field(default_factory=list)
    skipped: List[Span] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Deterministic, JSON-serializable view (spaCy objects excluded)."""
        return {
            "segments": [s.model_dump() for s in self.prepared.segments],
            "substitutions": [vars(s) for s in self.prepared.substitutions],
            "sentences": [
                {
                    "index": s.index,
                    "span": s.span.model_dump(),
                    "parse_source": s.parse_source,
                    "tokens": [
                        {"i": t.i, "text": t.text, "lemma": t.lemma, "pos": t.pos, "tag": t.tag, "dep": t.dep,
                         "head": t.head, "span": t.span.model_dump() if t.span else None, "synthetic": t.synthetic}
                        for t in s.tokens
                    ],
                }
                for s in self.sentences
            ],
            "repairs": [r.model_dump() for r in self.repairs],
            "issues": [a.model_dump() for a in self.issues],
            "skipped": [s.model_dump() for s in self.skipped],
        }


# ---------------------------------------------------------------------------
# Alignment helpers
# ---------------------------------------------------------------------------

def _plain_tokens(doc, original: str, sentence_start: int) -> Tuple[TokenView, ...]:
    return tuple(
        TokenView(
            i=t.i, text=original[sentence_start + t.idx:sentence_start + t.idx + len(t.text)], lemma=t.lemma_,
            pos=t.pos_, tag=t.tag_, dep=t.dep_, head=t.head.i,
            span=Span.of(original, sentence_start + t.idx, sentence_start + t.idx + len(t.text)),
        )
        for t in doc
    )


def _subject_of(token, depth: int = 0):
    """Grammatical subject of a verb, following coordination ('reviews and approves') to the first verb."""
    for child in token.children:
        if child.dep_ in ("nsubj", "nsubjpass"):
            return child
    if token.dep_ == "conj" and depth < 4 and token.head.i != token.i:
        return _subject_of(token.head, depth + 1)
    return None


def _governing_verb(token):
    current, steps = token, 0
    while steps < 6:
        if current.pos_ in ("VERB", "AUX") and current.tag_ in FINITE_TAGS + ("VB", "VBN", "VBG"):
            return current
        if current.head.i == current.i:
            return None
        current, steps = current.head, steps + 1
    return None


def _parse_score(doc) -> int:
    """Verbs with an identifiable subject, minus a penalty for a plural noun parsed as the sentence root."""
    with_subject = sum(1 for t in doc if t.pos_ == "VERB" and _subject_of(t) is not None)
    noun_roots = sum(1 for t in doc if t.dep_ == "ROOT" and t.tag_ == "NNS")
    return with_subject - 2 * noun_roots


def _base_form(word: str) -> str:
    """Third-person singular -> base form. The result is double-checked against spaCy's lemma after reparsing."""
    for suffix, replacement in (("ies", "y"), ("sses", "ss"), ("shes", "sh"), ("ches", "ch"),
                                ("xes", "x"), ("zzes", "zz"), ("oes", "o")):
        if word.endswith(suffix):
            return word[: -len(suffix)] + replacement
    return word[:-1]


# ---------------------------------------------------------------------------
# Repair
# ---------------------------------------------------------------------------

def _repair_candidates(doc) -> List[Tuple[int, str]]:
    """Plural-noun tokens sitting in a verb position. Returns (token index, detection rule)."""
    found: List[Tuple[int, str]] = []
    indices = set()
    for t in doc:
        if t.tag_ != "NNS" or not t.is_alpha or not t.text.islower() or not t.text.endswith("s"):
            continue
        following = [x for x in doc[t.i + 1:] if not x.is_punct and not x.is_space]
        if not following:
            continue  # nothing after it: cannot be a transitive verb with complement; left for coverage checks
        prev = doc[t.i - 1] if t.i > 0 else None
        rule = None
        if t.dep_ in ("ROOT", "advcl", "ccomp", "conj", "relcl", "xcomp", "pcomp") \
                and any(c.dep_ in ("dobj", "nsubj", "nsubjpass") for c in t.children):
            rule = "noun_with_verbal_arguments"  # the parser gave it a subject/object: it is used as a verb
        elif prev is not None and prev.pos_ in ("NOUN", "PROPN") and t.dep_ in ("ROOT", "conj", "compound", "nmod", "appos"):
            rule = "after_subject_noun"
        elif prev is not None and prev.lower_ in ("and", "or") and t.i >= 2:
            before = doc[t.i - 2]
            if before.tag_ in FINITE_TAGS or before.i in indices:
                rule = "coordinated_with_verb"
            elif _governing_verb(before) is not None and t.dep_ in ("conj", "compound", "nmod") \
                    and following[0].pos_ in _OBJECT_START_POS:
                rule = "coordinated_after_object"
        if rule:
            found.append((t.i, rule))
            indices.add(t.i)
    return found


def _expected_subject(doc, first_index: int) -> Optional[int]:
    own = next((c for c in doc[first_index].children if c.dep_ in ("nsubj", "nsubjpass")), None)
    if own is not None:
        return own.i
    prev = doc[first_index - 1] if first_index > 0 else None
    if prev is not None and (prev.pos_ in ("NOUN", "PROPN")
                             or (prev.dep_ in ("amod", "compound") and prev.head.i == first_index)):
        return prev.i
    if prev is not None and prev.lower_ in ("and", "or") and first_index >= 2:
        verb = _governing_verb(doc[first_index - 2])
        subject = _subject_of(verb) if verb is not None else None
        return subject.i if subject is not None else None
    return None


def _try_repair(nlp, sentence: ParsedSentence, original: str, index: int) -> Tuple[ParsedSentence, Optional[Repair], Optional[Ambiguity]]:
    doc = sentence.doc
    candidates = _repair_candidates(doc)
    if not candidates:
        return sentence, None, None

    cand_index = {i: rule for i, rule in candidates}
    s_start = sentence.span.start

    def starts_chain(i: int) -> bool:
        return not (i >= 2 and doc[i - 1].lower_ in ("and", "or", ",") and (i - 2) in cand_index)

    # Build the rewritten sentence piece by piece, recording where each piece came from
    pieces: List[Tuple[str, Optional[Tuple[int, int]], str]] = []  # (text, original local range, kind)
    for t in doc:
        local = (t.idx, t.idx + len(t.text))
        if t.i in cand_index:
            if starts_chain(t.i):
                pieces.append(("will ", None, "synthetic"))
            pieces.append((_base_form(t.lower_), local, "replaced"))
        else:
            pieces.append((t.text, local, "unchanged"))
        if t.whitespace_:
            pieces.append((t.whitespace_, (local[1], local[1] + len(t.whitespace_)), "unchanged"))

    mapping: List[OffsetMapping] = []
    piece_ranges: List[Tuple[int, int, Optional[Tuple[int, int]], str]] = []
    cursor = 0
    for text, local, kind in pieces:
        end = cursor + len(text)
        piece_ranges.append((cursor, end, local, kind))
        mapping.append(OffsetMapping(
            rewritten_start=cursor, rewritten_end=end, rewritten_text=text,
            original=Span.of(original, s_start + local[0], s_start + local[1]) if local else None,
        ))
        cursor = end
    rewritten = "".join(p[0] for p in pieces)
    new_doc = nlp(rewritten)

    # Align the new tokens to original spans
    checks: Dict[str, bool] = {}
    new_tokens: List[TokenView] = []
    orig_to_new: Dict[int, int] = {}
    orig_start_to_index = {t.idx: t.i for t in doc}
    alignment_ok = True
    for t in new_doc:
        t_end = t.idx + len(t.text)
        piece = next((p for p in piece_ranges if p[0] <= t.idx and t_end <= p[1]), None)
        if piece is None:
            alignment_ok = False
            span, synthetic = None, False
        elif piece[3] == "synthetic":
            span, synthetic = None, True
        elif piece[3] == "replaced":
            span, synthetic = Span.of(original, s_start + piece[2][0], s_start + piece[2][1]), False
        else:
            local_start = piece[2][0] + (t.idx - piece[0])
            span, synthetic = Span.of(original, s_start + local_start, s_start + local_start + len(t.text)), False
        if span is not None and piece[3] != "synthetic":
            orig_i = orig_start_to_index.get(span.start - s_start)
            if orig_i is not None:
                orig_to_new[orig_i] = t.i
        new_tokens.append(TokenView(
            i=t.i, text=span.text if span else t.text, lemma=t.lemma_, pos=t.pos_, tag=t.tag_, dep=t.dep_,
            head=t.head.i, span=span, synthetic=synthetic,
        ))

    checks["alignment_exact"] = alignment_ok and len(orig_to_new) == len(doc)
    checks["targets_became_verbs"] = checks["alignment_exact"] and all(
        new_doc[orig_to_new[i]].pos_ == "VERB" and new_doc[orig_to_new[i]].lemma_ == _base_form(doc[i].lower_)
        for i in cand_index
    )
    checks["other_lemmas_unchanged"] = checks["alignment_exact"] and all(
        new_doc[orig_to_new[t.i]].lemma_.lower() == t.lemma_.lower()
        for t in doc if t.i not in cand_index and not t.is_space
    )
    first = min(cand_index)
    expected = _expected_subject(doc, first)
    if expected is None or not checks["alignment_exact"]:
        checks["subject_unchanged"] = False
    else:
        new_subject = _subject_of(new_doc[orig_to_new[first]])
        checks["subject_unchanged"] = new_subject is not None and orig_to_new.get(expected) == new_subject.i
    checks["no_existing_modal_or_negation"] = all(
        not (i > 0 and (doc[i - 1].tag_ == "MD" or doc[i - 1].dep_ == "neg" or doc[i - 1].pos_ == "AUX"))
        for i in cand_index
    )
    checks["sentence_count_unchanged"] = len(list(new_doc.sents)) == len(list(doc.sents))
    checks["parse_improved"] = _parse_score(new_doc) > _parse_score(doc)

    accepted = all(checks.values())
    targets = [Span.of(original, s_start + doc[i].idx, s_start + doc[i].idx + len(doc[i].text)) for i in sorted(cand_index)]
    reason = "; ".join(
        f"'{doc[i].text}' was parsed as a plural noun ({doc[i].tag_}/{doc[i].dep_}) in a verb position "
        f"(rule: {cand_index[i]}) and was rewritten to the verb form '{_base_form(doc[i].lower_)}'"
        for i in sorted(cand_index)
    ) + ". The rewrite is used for parsing only; the inserted 'will' is synthetic, has no source span, " \
        "and must not be treated as tense or modality."
    repair = Repair(
        sentence_index=index, sentence=sentence.span, targets=targets,
        original_text=doc.text, rewritten_text=rewritten, reason=reason,
        checks=checks, accepted=accepted, mapping=mapping,
    )
    if accepted:
        return ParsedSentence(index=index, span=sentence.span, doc=new_doc, tokens=tuple(new_tokens),
                              parse_source="repaired", repair=repair), repair, None

    failed = sorted(k for k, v in checks.items() if not v)
    issue = Ambiguity(
        type="UNPARSEABLE_CLAUSE",
        message=f"The parse of this sentence looks wrong ({', '.join(repr(t.text) for t in targets)} read as a noun "
                f"in a verb position) and the automatic repair failed its safety checks ({', '.join(failed)}). "
                "The sentence is not interpreted rather than guessed.",
        evidence=[sentence.span] + targets,
    )
    rejected = ParsedSentence(index=index, span=sentence.span, doc=doc, tokens=sentence.tokens,
                              parse_source="original", repair=repair)
    return rejected, repair, issue


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def analyze(text: str) -> LinguisticAnalysis:
    """Preprocesses, segments, parses and (where safe) repairs every sentence of the text."""
    prepared = preprocess(text)
    analysis = LinguisticAnalysis(prepared=prepared)
    if not prepared.segments:
        return analysis

    nlp = get_nlp()
    original, normalized = prepared.original, prepared.normalized
    index = 0
    for segment in prepared.segments:
        segment_doc = nlp(normalized[segment.start:segment.end])
        for sent in segment_doc.sents:
            start = segment.start + sent.start_char
            end = segment.start + sent.end_char
            while start < end and normalized[start].isspace():
                start += 1
            while end > start and normalized[end - 1].isspace():
                end -= 1
            if start >= end:
                continue
            span = Span.of(original, start, end)
            if not any(ch.isalpha() for ch in span.text):
                analysis.skipped.append(span)
                continue
            doc = nlp(normalized[start:end])
            sentence = ParsedSentence(index=index, span=span, doc=doc, tokens=_plain_tokens(doc, original, start))
            sentence, repair, issue = _try_repair(nlp, sentence, original, index)
            if repair is not None:
                analysis.repairs.append(repair)
            if issue is not None:
                analysis.issues.append(issue)
            analysis.sentences.append(sentence)
            index += 1
    return analysis
