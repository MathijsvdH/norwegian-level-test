"""Question generation: asks the LLM for a multiple-choice grammar question.

The test loop decides *what* to ask (a CEFR level and a grammar area); this
module turns that into a prompt, puts the answer options together, checks the
result with `src.question_checks`, and writes a new question when a check
fails.

The options are grammatical variants of one word, so each question tests
grammar, not vocabulary. Where Norwegian has a small closed set of forms, the
wrong options are built in code: articles and determiners for noun gender,
and subject-before-verb for word order. For verb tense and
prepositions the model writes them, because they depend on the sentence.

The prompts contain no example sentences. In the first model comparison the
models copied the examples almost literally (see docs/evaluation_log.md), so
variety now comes from a topic and, for word order, a fronted element that
are picked at random in code. All prompt text lives at the top of this module
and is kept short: NorMistral only has a 2048-token context window.
"""

import random
from dataclasses import dataclass, field

from src import config
from src.llm import LLMOutputError, chat_structured
from src.models import CorrectionDraft, GrammarArea, Level, Question, QuestionDraft
from src.question_checks import correction_checks, determiner_family, equivalent_form, fill_gap, run_checks

# --- Prompts -----------------------------------------------------------------

SYSTEM_PROMPT = """You write multiple-choice grammar questions for a Norwegian (Bokmål) level test.
Rules:
- Write one natural, correct, complete Bokmål sentence ending with . or ? or !
- The sentence has exactly one gap, written as ___. Put nothing in brackets.
- Exactly one answer fits the gap. The answer's words appear only in the gap.
- The explanation is one short English sentence about the rule.
Reply with JSON with the keys: sentence, answer, distractors, explanation."""

LEVEL_DESCRIPTIONS = {
    "A1": "very common everyday words, one short main clause, present tense.",
    "A2": "everyday topics, simple main clauses, past tense, 'og'/'men'.",
    "B1": "familiar topics, subordinate clauses (fordi, når, at), perfect tense.",
    "B2": (
        "abstract topics (society, work life, environment), longer sentences, "
        "past perfect (hadde + participle), s-passive or bli-passive, precise vocabulary."
    ),
}

AREA_INSTRUCTIONS = {
    "word_order": (
        "word order (V2/inversion). The sentence starts with the fronted element given "
        "below, directly followed by the gap. The gap replaces two parts: the finite verb "
        "and then the subject. Neither the verb nor the subject appears anywhere else in "
        "the sentence. The answer is the verb followed by the subject. "
        "distractors: empty list."
    ),
    "noun_gender": (
        "noun gender and agreement. The gap is the article or determiner (en, ei, et, "
        "den, det or de) before a noun, or before an adjective and a noun. It must agree "
        "with the noun's gender, number and definiteness. distractors: empty list."
    ),
    "verb_tense": (
        "verb tenses. The gap is the verb (or auxiliary + verb). Include a time word so "
        "only one tense fits. distractors: three other forms of the same verb "
        "(infinitive, present, past, perfect) that are wrong in this sentence."
    ),
    "preposition": (
        "prepositions. The gap is one preposition in a fixed expression where only one "
        "preposition is correct. distractors: three other common prepositions that are "
        "wrong in this sentence."
    ),
}

TOPICS = [
    "food", "weather", "school", "family", "sports", "housing", "nature",
    "transport", "work", "holidays", "health", "technology", "friends", "money",
]
FRONTED = [
    "I morgen", "Om kvelden", "På lørdag", "Etter skolen", "Hjemme",
    "Neste uke", "Om vinteren", "Etterpå", "Klokka åtte", "I fjor",
]

USER_PROMPT = """Write one multiple-choice gap question.
Level {level}: {level_description}
Grammar area: {area_instruction}
Topic: {topic}.{fronted_line}
Reply with JSON only."""

# --- Prompts: correct-the-sentence ---------------------------------------------

CORRECTION_SYSTEM_PROMPT = """You write correct-the-sentence questions for a Norwegian (Bokmål) level test.
Rules:
- Write one natural, complete Bokmål sentence ending with . or ? or !
- Put exactly one grammar error in it, of the kind asked for. Everything else is correct.
- corrected_sentence is the same sentence with only that error fixed.
- Put nothing in brackets.
- The explanation is one short English sentence about the error and the rule.
Reply with JSON with the keys: sentence_with_error, corrected_sentence, explanation."""

CORRECTION_ERRORS = {
    "word_order": "word order: after a fronted element (time or place) the verb does not come "
                  "second, because the subject was put before the verb.",
    "noun_gender": "noun gender and agreement: a wrong article, determiner or adjective form "
                   "for the noun's gender, number or definiteness.",
    "verb_tense": "verb tenses: a wrong tense or verb form for the time the sentence is about.",
    "preposition": "prepositions: a wrong preposition in a fixed expression.",
}

CORRECTION_USER_PROMPT = """Write one correct-the-sentence question.
Level {level}: {level_description}
The error: {error}
Topic: {topic}.
Reply with JSON only."""

# Each question gets the answer plus at most this many wrong options.
MAX_DISTRACTORS = 3


def min_distractors(grammar_area: GrammarArea) -> int:
    """The fewest wrong options a question needs.

    A two-word word order answer ('reiser jeg') has only one other order, so
    word order questions may have 2 options. The rating uses the number of
    options to account for lucky guesses.
    """
    return 1 if grammar_area == "word_order" else 2


@dataclass
class Generation:
    """A generated question plus what it took to get it, for the evaluation."""

    question: Question
    llm_calls: int
    # One {"check": ..., "detail": ..., "sentence": ...} per rejected question, in order.
    rejections: list[dict] = field(default_factory=list)


class QuestionGenerationError(RuntimeError):
    """Raised when no question passes the checks within `config.MAX_GENERATION_TRIES`."""

    def __init__(self, message: str, llm_calls: int, rejections: list[dict]):
        super().__init__(message)
        self.llm_calls = llm_calls
        self.rejections = rejections


def build_user_prompt(level: Level, grammar_area: GrammarArea, topic: str, fronted: str | None) -> str:
    """Fill the user prompt for one level, grammar area and topic."""
    return USER_PROMPT.format(
        level=level,
        level_description=LEVEL_DESCRIPTIONS[level],
        area_instruction=AREA_INSTRUCTIONS[grammar_area],
        topic=topic,
        fronted_line=f"\nFronted element: {fronted}" if fronted else "",
    )


def _match_case(word: str, like: str) -> str:
    """Capitalise `word` if `like` is capitalised (when the gap starts the sentence)."""
    return word[:1].upper() + word[1:] if like[:1].isupper() else word


def build_distractors(draft: QuestionDraft, grammar_area: GrammarArea, rng: random.Random) -> list[str]:
    """Return the wrong options for a question; an empty list if none can be made.

    - noun gender: other forms from the answer's determiner family, without
      the form that is equally correct ('en' and 'ei' are both right for a
      feminine noun, so 'ei' is never a wrong option when 'en' is the answer)
    - word order: the subject before the verb
    - verb tense and prepositions: the model's own distractors
    """
    answer = draft.answer
    if grammar_area == "noun_gender":
        family = determiner_family(answer)
        if family is None:
            return []
        excluded = {answer.lower(), equivalent_form(answer)}
        candidates = [form for form in family if form not in excluded]
        picked = rng.sample(candidates, min(MAX_DISTRACTORS, len(candidates)))
        return [_match_case(form, answer) for form in picked]

    if grammar_area == "word_order":
        # Subject before verb: the one order a V2 learner gets wrong. The
        # subject stays one unit; scrambling all words (tried in run 3) gave
        # nonsense options like 'produsentene de ble lokale'.
        verb, *subject = answer.split()
        return [" ".join([*subject, verb])] if subject else []

    return [d for d in draft.distractors if d.lower() != answer.lower()][:MAX_DISTRACTORS]


def generate_question(
    level: Level,
    grammar_area: GrammarArea,
    *,
    model: str | None = None,
    earlier: list[str] | None = None,
    rng: random.Random | None = None,
    judge: bool = config.JUDGE_CHECK,
) -> Generation:
    """Generate one checked multiple-choice question at `level` for `grammar_area`.

    Each try picks a topic (and for word order a fronted element), asks the
    model for a question, builds the options, and runs the content checks. A
    question that fails a check is recorded as a rejection and the next try
    picks a new topic, because the same prompt at the same temperature often
    gives the same mistake again.

    `earlier` holds the sentences already asked, so repeats are caught in
    code. They are not sent to the model: in the first comparison, sentences
    in the prompt were copied instead of avoided. `rng` makes the topic and
    option choices reproducible, so models can be compared on the same topics.

    Raises `QuestionGenerationError` if no question passes within
    `config.MAX_GENERATION_TRIES`.
    """
    model = model or config.MODEL
    rng = rng or random.Random()
    earlier = earlier or []
    rejections: list[dict] = []
    llm_calls = 0

    for _ in range(config.MAX_GENERATION_TRIES):
        topic = rng.choice(TOPICS)
        fronted = rng.choice(FRONTED) if grammar_area == "word_order" else None
        try:
            draft, attempts = chat_structured(
                QuestionDraft,
                SYSTEM_PROMPT,
                build_user_prompt(level, grammar_area, topic, fronted),
                purpose="generate_question",
                temperature=config.GENERATION_TEMPERATURE,
                model=model,
            )
        except LLMOutputError as exc:
            llm_calls += config.MAX_RETRIES
            rejections.append({"check": "invalid_output", "detail": str(exc), "sentence": ""})
            continue
        llm_calls += attempts
        rejections += [
            {"check": "invalid_output", "detail": "retried by src.llm", "sentence": ""}
        ] * (attempts - 1)

        distractors = build_distractors(draft, grammar_area, rng)
        if len(distractors) < min_distractors(grammar_area):
            rejections.append({
                "check": "too_few_options",
                "detail": f"only {len(distractors)} wrong option(s) for answer '{draft.answer}'",
                "sentence": draft.sentence,
            })
            continue
        options = [draft.answer, *distractors]
        rng.shuffle(options)
        question = Question(
            level=level,
            grammar_area=grammar_area,
            sentence=draft.sentence,
            options=options,
            answer=draft.answer,
            explanation=draft.explanation,
            topic=topic,
            model=model,
        )

        try:
            failure = run_checks(question, fronted=fronted, earlier=earlier, model=model, judge=judge)
        except LLMOutputError as exc:  # the judge itself gave no valid output
            failure = ("judge_failed", f"judge gave no valid verdict: {exc}")
        # The judge is the last check, so it only ran if no earlier check failed.
        judge_ran = failure is None or failure[0] in ("answer_judged_wrong", "distractor_also_correct", "judge_failed")
        if judge and judge_ran:
            llm_calls += 1
        if failure is None:
            return Generation(question, llm_calls, rejections)
        rejections.append({"check": failure[0], "detail": failure[1], "sentence": question.sentence})

    raise QuestionGenerationError(
        f"no {level} {grammar_area} question passed the checks in "
        f"{config.MAX_GENERATION_TRIES} tries",
        llm_calls,
        rejections,
    )


def generate_correction(
    level: Level,
    grammar_area: GrammarArea,
    *,
    model: str | None = None,
    earlier: list[str] | None = None,
    rng: random.Random | None = None,
    judge: bool = config.JUDGE_CHECK,
) -> Generation:
    """Generate one checked correct-the-sentence question at `level` for `grammar_area`.

    Works like `generate_question`: pick a topic, ask the model, run the
    checks (`question_checks.correction_checks`), and try again with a new
    topic when a check fails. The result is a `Question` of type
    'correct_sentence' whose `answer` is the corrected sentence.

    Raises `QuestionGenerationError` if no question passes within
    `config.MAX_GENERATION_TRIES`.
    """
    model = model or config.MODEL
    rng = rng or random.Random()
    earlier = earlier or []
    if grammar_area == "word_order":
        return _word_order_correction(level, model=model, earlier=earlier, rng=rng, judge=judge)
    rejections: list[dict] = []
    llm_calls = 0

    for _ in range(config.MAX_GENERATION_TRIES):
        topic = rng.choice(TOPICS)
        prompt = CORRECTION_USER_PROMPT.format(
            level=level,
            level_description=LEVEL_DESCRIPTIONS[level],
            error=CORRECTION_ERRORS[grammar_area],
            topic=topic,
        )
        try:
            draft, attempts = chat_structured(
                CorrectionDraft,
                CORRECTION_SYSTEM_PROMPT,
                prompt,
                purpose="generate_correction",
                temperature=config.GENERATION_TEMPERATURE,
                model=model,
            )
        except LLMOutputError as exc:
            llm_calls += config.MAX_RETRIES
            rejections.append({"check": "invalid_output", "detail": str(exc), "sentence": ""})
            continue
        llm_calls += attempts

        question = Question(
            type="correct_sentence",
            level=level,
            grammar_area=grammar_area,
            sentence=draft.sentence_with_error,
            answer=draft.corrected_sentence,
            explanation=draft.explanation,
            topic=topic,
            model=model,
        )
        try:
            failure = correction_checks(question, earlier=earlier, model=model, judge=judge)
        except LLMOutputError as exc:
            failure = ("judge_failed", f"judge gave no valid verdict: {exc}")
        if judge and (failure is None or failure[0] in ("error_not_found", "correction_wrong", "judge_failed")):
            llm_calls += 1
        if failure is None:
            return Generation(question, llm_calls, rejections)
        rejections.append({"check": failure[0], "detail": failure[1], "sentence": question.sentence})

    raise QuestionGenerationError(
        f"no {level} {grammar_area} correction question passed the checks in "
        f"{config.MAX_GENERATION_TRIES} tries",
        llm_calls,
        rejections,
    )


def _word_order_correction(
    level: Level, *, model: str, earlier: list[str], rng: random.Random, judge: bool
) -> Generation:
    """Build a word order correction question from a checked multiple-choice one.

    Asked to write a sentence with a word order error, the model kept writing
    correct sentences. A word order multiple-choice question already has both
    versions: its gap filled with the wrong option (subject before verb) is the
    sentence with the error, filled with the answer it is the correction.
    """
    generation = generate_question(level, "word_order", model=model, earlier=earlier, rng=rng, judge=judge)
    mc = generation.question
    wrong = next(option for option in mc.options if option != mc.answer)
    question = Question(
        type="correct_sentence",
        level=level,
        grammar_area="word_order",
        sentence=fill_gap(mc.sentence, wrong),
        answer=fill_gap(mc.sentence, mc.answer),
        explanation=mc.explanation,
        topic=mc.topic,
        model=model,
    )
    return Generation(question, generation.llm_calls, generation.rejections)
