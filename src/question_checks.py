"""Content checks for generated multiple-choice questions.

The prompt asks the model for a good question, but a model can't be relied on
to follow rules like "the answer appears only in the gap". These checks
enforce such rules in code. Each check returns `None` when the question passes
or a short explanation of the problem when it fails. The generator rejects a
failing question and writes a new one, and records which check caused the
rejection. That count is part of the evaluation: it shows which rules the
models break most often.

The checks run cheapest first: plain text checks, then spaCy, then the LLM
judge.
"""

import difflib
import re
from functools import lru_cache

import spacy

from src import config
from src.llm import chat_structured
from src.models import Question, SentencePairJudgement, judge_schema

# --- Prompt for the one-right-answer judge -------------------------------------

JUDGE_SYSTEM_PROMPT = """You check a question in a Norwegian (Bokmål) grammar test.
For each option, decide whether the sentence is correct, natural Bokmål when the
gap (___) is filled with that option.
Reply with JSON with the key: correct_options (every option that gives a correct
sentence; it may be empty)."""

JUDGE_USER_PROMPT = """Sentence: {sentence}
Options: {options}"""

# --- Word lists ----------------------------------------------------------------

# Determiners that change form with the noun's gender, number and
# definiteness. A noun gender answer must come from one of these families,
# and its wrong options are the other members of the same family.
DETERMINER_FAMILIES = [
    ["en", "ei", "et", "den", "det", "de"],
    ["min", "mi", "mitt", "mine"],
    ["din", "di", "ditt", "dine"],
    ["sin", "si", "sitt", "sine"],
    ["vår", "vårt", "våre"],
    ["denne", "dette", "disse"],
]

# Feminine nouns may take the masculine form in Bokmål ("ei bok" and "en bok"
# are both correct), so these pairs are never each other's wrong option.
EQUIVALENT_FORMS = {"en": "ei", "ei": "en", "min": "mi", "mi": "min", "din": "di", "di": "din", "sin": "si", "si": "sin"}

# Word classes (Universal POS tags) per grammar area.
VERB_POS = {"VERB", "AUX"}
SUBJECT_POS = {"PRON", "NOUN", "PROPN"}
# For verb tense the check is reversed: it rejects answers tagged as clearly
# another word class. Requiring VERB/AUX gave false alarms, because the small
# spaCy model tags the verb "så" (past tense of "se") as the conjunction "så".
NOT_VERB_POS = {"NOUN", "PROPN", "ADP", "DET", "ADJ", "PRON", "NUM"}


def determiner_family(word: str) -> list[str] | None:
    """Return the determiner family `word` belongs to, or None if it is no determiner."""
    for family in DETERMINER_FAMILIES:
        if word.lower() in family:
            return family
    return None


def equivalent_form(word: str) -> str | None:
    """Return the form that is equally correct as `word` (en ↔ ei), if any."""
    return EQUIVALENT_FORMS.get(word.lower())


def fill_gap(sentence: str, answer: str) -> str:
    """Return the sentence with the gap replaced by `answer`."""
    return sentence.replace(config.BLANK, answer, 1)


def _contains_phrase(text: str, phrase: str) -> bool:
    """Whether `phrase` occurs in `text` as whole words, ignoring case."""
    return re.search(rf"\b{re.escape(phrase.lower())}\b", text.lower()) is not None


# --- Cheap text checks ---------------------------------------------------------


def answer_in_sentence(question: Question) -> str | None:
    """The answer must not already be written elsewhere in the sentence.

    Single short words (articles and prepositions such as 'en', 'i', 'på')
    are skipped: they legitimately occur elsewhere in a sentence, and
    flagging them would reject many good questions.
    """
    answer = question.answer
    if question.grammar_area == "word_order":
        # Word order answers are checked word by word, without the short-word
        # exception: in run 3, 'Etterpå ___ følte hun seg mye bedre …' with
        # answer 'sov hun' passed, because 'hun' is only three letters.
        for word in answer.split():
            if _contains_phrase(question.sentence, word):
                return f"'{word}' from the answer '{answer}' also appears in the sentence"
        return None
    # The short-word exception is only for articles and prepositions. For verbs
    # it let through 'Ige var på besøk hos bestefaren sin ___ i går.' with the
    # answer 'var' (found in a real test).
    if question.grammar_area in ("noun_gender", "preposition") and " " not in answer and len(answer) <= 3:
        return None
    if _contains_phrase(question.sentence, answer):
        return f"answer '{answer}' already appears in the sentence"
    return None


def repeated_word(question: Question) -> str | None:
    """Filling the gap must not put the same word twice in a row.

    Catches answers that repeat a word already next to the gap, such as
    'Etter jobben ___ vi hjem.' with answer 'går vi' ('går vi vi hjem').
    """
    words = re.findall(r"\w+", fill_gap(question.sentence, question.answer).lower())
    for first, second in zip(words, words[1:]):
        if first == second:
            return f"'{question.answer}' gives the repeated word '{first} {second}'"
    return None


def brackets_in_sentence(question: Question) -> str | None:
    """The sentence must not contain brackets.

    In run 2 the models put the hint inside the sentence, as in
    'Jeg ___ (å bruke) mobilen min nå.'.
    """
    if re.search(r"[()\[\]{}]", question.sentence):
        return "sentence contains brackets"
    return None


def incomplete_sentence(question: Question) -> str | None:
    """The filled-in sentence must be a complete sentence.

    Catches fragments such as 'Etterpå ___,' from run 2: it needs at least
    `config.MIN_SENTENCE_WORDS` words and must end with . ! or ?
    """
    filled = fill_gap(question.sentence, question.answer)
    if len(filled.split()) < config.MIN_SENTENCE_WORDS:
        return f"only {len(filled.split())} words"
    if not filled.rstrip().endswith((".", "!", "?")):
        return "does not end with . ! or ?"
    return None


def fronted_missing(question: Question, fronted: str | None) -> str | None:
    """A word order question must start with the fronted element it was given."""
    if fronted and not question.sentence.lower().startswith(fronted.lower()):
        return f"sentence does not start with the fronted element '{fronted}'"
    return None


def too_similar(question: Question, earlier: list[str]) -> str | None:
    """The sentence must not be a near-copy of a question asked earlier."""
    for sentence in earlier:
        ratio = difflib.SequenceMatcher(None, question.sentence.lower(), sentence.lower()).ratio()
        if ratio > config.SIMILARITY_THRESHOLD:
            return f"{ratio:.2f} similar to earlier question '{sentence}'"
    return None


# --- spaCy checks --------------------------------------------------------------


@lru_cache(maxsize=1)
def _nlp() -> spacy.language.Language:
    """Load the Norwegian spaCy pipeline once, on first use."""
    return spacy.load(config.SPACY_MODEL)


def _gap_tokens(sentence: str, option: str) -> list[spacy.tokens.Token]:
    """The spaCy tokens of `option` when it is placed in the gap.

    The option is analysed inside the full sentence, because a word's class
    depends on its context ('for' is a preposition in one sentence and a
    conjunction in another).
    """
    start = sentence.index(config.BLANK)
    end = start + len(option)
    doc = _nlp()(fill_gap(sentence, option))
    return [token for token in doc if start <= token.idx < end]


def wrong_word_class(question: Question) -> str | None:
    """The options must be the kind of word the grammar area is about.

    - preposition: the answer and every wrong option are prepositions
    - verb tense: no option is tagged as a clearly different word class
    - noun gender: the answer is an article or determiner (the wrong options
      come from the same family, see `DETERMINER_FAMILIES`)
    - word order: the answer starts with the verb and contains a subject,
      since that is what V2 inversion is (the wrong option is the subject
      before the verb, so it is not checked)
    """
    area = question.grammar_area
    if area == "noun_gender":
        if determiner_family(question.answer) is None:
            return f"'{question.answer}' is not an article or determiner"
        return None

    to_check = [question.answer] if area == "word_order" else question.options
    for option in to_check:
        tokens = _gap_tokens(question.sentence, option)
        tags = [t.pos_ for t in tokens]
        if not tags:
            return f"spaCy found no tokens for '{option}'"
        if area == "preposition":
            ok = all(tag == "ADP" for tag in tags)
        elif area == "verb_tense":
            # A Norwegian verb form gets a VerbForm feature from spaCy; an
            # English word like 'had' (accepted by the judge in runs 2–4)
            # does not. The verb 'så' is the one exception: spaCy reads it
            # as the conjunction 'så'. (Run 4 showed that letting through
            # every conjunction let 'had' through as well.)
            has_verb_form = any("VerbForm" in t.morph.to_dict() for t in tokens)
            ok = not any(tag in NOT_VERB_POS for tag in tags) and (has_verb_form or option.lower() == "så")
        else:  # word_order
            ok = tags[0] in VERB_POS and any(tag in SUBJECT_POS for tag in tags[1:])
        if not ok:
            return f"'{option}' is tagged {tags}, which doesn't fit {area}"
    return None


def agreement_error(question: Question) -> str | None:
    """For noun gender, the answer must agree with its noun.

    Uses spaCy's morphology on the sentence with the answer filled in:
    - gender: a neuter noun needs a neuter determiner and the other way round
      (masculine 'en' with a feminine noun is allowed, as in 'en bok')
    - number: singular and plural must match
    - definiteness: an indefinite article ('en', 'ei', 'et') can't stand
      before a definite noun or a definite adjective form ('en nye laptopen',
      'et store hus')

    Found in run 2: the answer key itself was often wrong in exactly this way.
    Possessives aren't tagged as determiners by the small spaCy model, so they
    aren't checked here; the judge covers them.
    """
    if question.grammar_area != "noun_gender":
        return None
    tokens = _gap_tokens(question.sentence, question.answer)
    if len(tokens) != 1 or tokens[0].pos_ != "DET":
        return None
    det = tokens[0]
    noun = det.head
    # PROPN too: the small model sometimes tags a common noun as a proper
    # noun ('eple' in 'et røde eple', run 4). Such a token has no gender,
    # so only the number and definiteness rules below can apply to it.
    if noun.pos_ not in ("NOUN", "PROPN"):
        return None

    det_m, noun_m = det.morph.to_dict(), noun.morph.to_dict()
    if det_m.get("Number") and noun_m.get("Number") and det_m["Number"] != noun_m["Number"]:
        return f"'{det.text}' ({det_m['Number']}) doesn't match '{noun.text}' ({noun_m['Number']})"
    if noun_m.get("Number") == "Sing" and det_m.get("Gender") and noun_m.get("Gender"):
        if (det_m["Gender"] == "Neut") != (noun_m["Gender"] == "Neut"):
            return f"'{det.text}' ({det_m['Gender']}) doesn't match '{noun.text}' ({noun_m['Gender']})"
    if det_m.get("PronType") == "Art":
        between = [t for t in det.doc[det.i + 1 : noun.i] if t.pos_ == "ADJ"]
        if noun_m.get("Definite") == "Def" or any(t.morph.to_dict().get("Definite") == "Def" for t in between):
            return f"indefinite '{det.text}' before a definite form in '{det.doc[det.i : noun.i + 1].text}'"
    return None


SUBJECT_DEPS = {"nsubj", "nsubj:pass", "expl"}


def missing_subject(question: Question) -> str | None:
    """The filled-in sentence must have a subject somewhere.

    Catches sentences such as 'I ___ på kino med vennene mine i går.' (run 4),
    where the model wrote the English 'I' instead of 'Jeg'. A subject anywhere
    in the sentence is enough: requiring it on the main verb also rejected
    good sentences like 'Hjemme er det en stor sofa.', because the parser
    attached 'det' elsewhere.
    """
    if not has_subject(fill_gap(question.sentence, question.answer)):
        return "spaCy finds no subject in the sentence"
    return None


def has_subject(sentence: str) -> bool:
    """Whether spaCy finds a subject (or formal 'det') anywhere in the sentence.

    A preposition never is a subject. Without that rule 'I var i Spania
    forrige sommer.' passed (run 5): spaCy tagged 'I' as a preposition and
    still labelled it as the subject.
    """
    return any(token.dep_ in SUBJECT_DEPS and token.pos_ != "ADP" for token in _nlp()(sentence))


# --- LLM check -----------------------------------------------------------------


def not_one_right_answer(question: Question, model: str) -> tuple[str, str] | None:
    """Let the model judge every option; exactly the answer must be correct.

    Returns ('answer_judged_wrong', ...) when the judge rejects the answer key
    and ('distractor_also_correct', ...) when it accepts a wrong option too,
    so the evaluation can tell the two failures apart.

    The judge is the same model that wrote the question and tends to agree
    with itself, so passing doesn't prove the question is good; it only
    catches part of the problems. The hand check measures how much.
    """
    verdict, _ = chat_structured(
        judge_schema(question.options),
        JUDGE_SYSTEM_PROMPT,
        JUDGE_USER_PROMPT.format(sentence=question.sentence, options=" / ".join(question.options)),
        purpose="judge_question",
        temperature=config.GRADING_TEMPERATURE,
        model=model,
    )
    judged = set(verdict.correct_options)
    if question.answer not in judged:
        return "answer_judged_wrong", f"judge accepted {sorted(judged)}, not the answer '{question.answer}'"
    if len(judged) > 1:
        return "distractor_also_correct", f"judge also accepted {sorted(judged - {question.answer})}"
    return None


def run_checks(
    question: Question,
    *,
    fronted: str | None,
    earlier: list[str],
    model: str,
    judge: bool,
) -> tuple[str, str] | None:
    """Run all checks in order and return the first failure as (check, detail).

    Returns `None` if the question passes every check.
    """
    checks = [
        ("answer_in_sentence", lambda: answer_in_sentence(question)),
        ("repeated_word", lambda: repeated_word(question)),
        ("brackets_in_sentence", lambda: brackets_in_sentence(question)),
        ("incomplete_sentence", lambda: incomplete_sentence(question)),
        ("fronted_missing", lambda: fronted_missing(question, fronted)),
        ("too_similar", lambda: too_similar(question, earlier)),
        ("wrong_word_class", lambda: wrong_word_class(question)),
        ("agreement_error", lambda: agreement_error(question)),
        ("missing_subject", lambda: missing_subject(question)),
    ]
    for name, check in checks:
        detail = check()
        if detail:
            return name, detail
    if judge:
        return not_one_right_answer(question, model)
    return None


# --- Correct-the-sentence questions --------------------------------------------

PAIR_JUDGE_SYSTEM_PROMPT = """You check two Norwegian (Bokmål) sentences for a grammar test.
For each sentence, decide whether it is correct, natural Bokmål.
Reply with JSON with the keys: error_sentence_is_correct, corrected_sentence_is_correct."""

PAIR_JUDGE_USER_PROMPT = """Sentence with an error: {sentence}
Corrected sentence: {corrected}"""


def normalise_sentence(text: str) -> str:
    """Lowercase, collapse whitespace and drop final punctuation, for comparing sentences."""
    return " ".join(text.lower().split()).rstrip(" .!?")


def word_changes(a: str, b: str) -> int:
    """How many words differ between two sentences (the larger side of each change)."""
    words_a, words_b = normalise_sentence(a).split(), normalise_sentence(b).split()
    matcher = difflib.SequenceMatcher(None, words_a, words_b)
    return sum(
        max(i2 - i1, j2 - j1)
        for op, i1, i2, j1, j2 in matcher.get_opcodes()
        if op != "equal"
    )


def correction_checks(question: Question, *, earlier: list[str], model: str, judge: bool) -> tuple[str, str] | None:
    """Checks for a correct-the-sentence question; returns the first failure as (check, detail).

    - the two sentences must differ, by at most `config.MAX_CHANGED_WORDS`
      words, so there is one clear error to find
    - both sentences complete, without brackets, not a repeat
    - the LLM must judge the error sentence wrong and the correction right
    """
    changes = word_changes(question.sentence, question.answer)
    if changes == 0:
        return "no_error", "the sentence and its correction are the same"
    if changes > config.MAX_CHANGED_WORDS:
        return "too_many_changes", f"{changes} words differ between the sentence and its correction"
    for sentence in (question.sentence, question.answer):
        if re.search(r"[()\[\]{}]", sentence):
            return "brackets_in_sentence", f"brackets in '{sentence}'"
        if len(sentence.split()) < config.MIN_SENTENCE_WORDS or not sentence.endswith((".", "!", "?")):
            return "incomplete_sentence", f"'{sentence}' is not a complete sentence"
    if not has_subject(question.answer):
        return "missing_subject", f"spaCy finds no subject in '{question.answer}'"
    detail = too_similar(question, earlier)
    if detail:
        return "too_similar", detail
    if not judge:
        return None

    verdict, _ = chat_structured(
        SentencePairJudgement,
        PAIR_JUDGE_SYSTEM_PROMPT,
        PAIR_JUDGE_USER_PROMPT.format(sentence=question.sentence, corrected=question.answer),
        purpose="judge_correction",
        temperature=config.GRADING_TEMPERATURE,
        model=model,
    )
    if verdict.error_sentence_is_correct:
        return "error_not_found", "the judge found no error in the sentence with the error"
    if not verdict.corrected_sentence_is_correct:
        return "correction_wrong", "the judge found the corrected sentence wrong"
    return None
