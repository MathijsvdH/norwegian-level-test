"""Grading of open answers (correct-the-sentence questions): spaCy + LLM.

Multiple-choice answers need no grader: they are right exactly when they are
the answer key. An open answer can be right in more ways than the reference
correction, so it is graded in three steps:

1. Shortcuts without the LLM: an answer equal to the reference correction
   (ignoring case, spaces and final punctuation) is right; an answer equal
   to the sentence with the error (or empty) is wrong.
2. spaCy analysis: the words where the learner's sentence differs from the
   reference, with their word class and morphology (tense, gender,
   definiteness, ...). This tells the LLM *what* differs grammatically, so it
   doesn't have to find the difference itself.
3. LLM verdict, `config.CONSISTENCY_RUNS` times: right or wrong, the grammar
   area of any remaining mistake, and an explanation. If the verdicts
   disagree, the answer is flagged as inconsistent and doesn't count toward
   the rating; a verdict the grader isn't sure of shouldn't move a level.
"""

import difflib
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache

import spacy

from src import config
from src.llm import LLMOutputError, chat_structured
from src.models import Question, Verdict
from src.question_checks import normalise_sentence

# --- Prompts -------------------------------------------------------------------

GRADER_SYSTEM_PROMPT = """You grade an answer in a Norwegian (Bokmål) grammar test.
The learner got a sentence with one grammar error and had to write it correctly.
Decide whether the learner's sentence is correct Bokmål that fixes the error
without changing the meaning. A different correct fix than the reference also
counts as correct. Ignore capitalisation and final punctuation.
Check that verb tenses fit the time words: a finished time in the past (such as
"i går" or "i fjor") needs the simple past, not the present perfect.
Reply with JSON with the keys: correct, error_area, explanation.
error_area is the grammar area of the mistake left in the learner's sentence
(word_order, noun_gender, verb_tense or preposition), or null if it is correct.
The explanation is one or two English sentences addressed to the learner."""

GRADER_USER_PROMPT = """Sentence with the error: {sentence}
The error is about: {area}
Reference correction: {reference}
Learner's answer: {learner}
Where the learner's answer differs from the reference (from spaCy):
{analysis}"""


@dataclass
class GradeResult:
    """The outcome of grading one open answer.

    `correct` is None when the verdicts disagreed; such an answer is stored
    but doesn't count toward the rating.
    """

    correct: bool | None
    consistent: bool
    method: str  # "exact", "unchanged" or "llm"
    explanation: str
    error_area: str | None
    analysis: str = ""
    verdicts: list[dict] = field(default_factory=list)


@lru_cache(maxsize=1)
def _nlp() -> spacy.language.Language:
    """Load the Norwegian spaCy pipeline once, on first use."""
    return spacy.load(config.SPACY_MODEL)


def _describe(tokens) -> str:
    """'bodde (VERB, Tense=Past) jeg (PRON)' for a span of spaCy tokens."""
    parts = []
    for token in tokens:
        morph = str(token.morph)
        parts.append(f"{token.text} ({token.pos_}{', ' + morph if morph else ''})")
    return " ".join(parts) or "(nothing)"


def analyse_difference(reference: str, learner: str) -> str:
    """Describe, word by word, where the learner's sentence differs from the reference.

    Both sentences are analysed by spaCy and aligned on their words; every
    changed, missing or extra stretch is listed with word class and
    morphology. Example line:
      reference: bodde (VERB, Tense=Past) jeg (PRON) | learner: jeg (PRON) bodde (VERB, Tense=Past)
    """
    ref_doc, learner_doc = _nlp()(reference), _nlp()(learner)
    ref_words = [t.text.lower() for t in ref_doc if not t.is_punct]
    learner_words = [t.text.lower() for t in learner_doc if not t.is_punct]
    ref_tokens = [t for t in ref_doc if not t.is_punct]
    learner_tokens = [t for t in learner_doc if not t.is_punct]

    lines = []
    matcher = difflib.SequenceMatcher(None, ref_words, learner_words)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op != "equal":
            lines.append(f"reference: {_describe(ref_tokens[i1:i2])} | learner: {_describe(learner_tokens[j1:j2])}")
    return "\n".join(lines) or "(no differences)"


def grade(question: Question, learner_answer: str, model: str | None = None) -> GradeResult:
    """Grade the learner's correction of `question` (a correct-the-sentence question)."""
    model = model or config.MODEL
    learner = learner_answer.strip()

    if normalise_sentence(learner) == normalise_sentence(question.answer):
        return GradeResult(True, True, "exact", question.explanation, None)
    if not learner or normalise_sentence(learner) == normalise_sentence(question.sentence):
        return GradeResult(
            False, True, "unchanged",
            "The sentence still contains the error. " + question.explanation,
            question.grammar_area,
        )

    analysis = analyse_difference(question.answer, learner)
    prompt = GRADER_USER_PROMPT.format(
        sentence=question.sentence,
        area=question.grammar_area.replace("_", " "),
        reference=question.answer,
        learner=learner,
        analysis=analysis,
    )
    verdicts: list[Verdict] = []
    for _ in range(config.CONSISTENCY_RUNS):
        try:
            verdict, _ = chat_structured(
                Verdict, GRADER_SYSTEM_PROMPT, prompt,
                purpose="grade_answer", temperature=config.CONSISTENCY_TEMPERATURE, model=model,
            )
            verdicts.append(verdict)
        except LLMOutputError:
            pass  # a run without a valid verdict makes the grading inconsistent below

    as_dicts = [v.model_dump() for v in verdicts]
    outcomes = {v.correct for v in verdicts}
    if len(verdicts) < config.CONSISTENCY_RUNS or len(outcomes) != 1:
        return GradeResult(
            None, False, "llm",
            "The grader wasn't sure about this answer, so it doesn't count toward your level. "
            "The reference correction is shown above.",
            None, analysis, as_dicts,
        )

    correct = outcomes.pop()
    areas = Counter(v.error_area for v in verdicts if v.error_area)
    error_area = None if correct else (areas.most_common(1)[0][0] if areas else question.grammar_area)
    return GradeResult(correct, True, "llm", verdicts[0].explanation, error_area, analysis, as_dicts)
