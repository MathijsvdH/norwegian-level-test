"""Central configuration: model choice, LLM settings and the test's fixed vocabularies.

Everything that is tuned or swapped during the evaluation lives here, so an
experiment (e.g. comparing models) only ever changes this one file.
"""

from pathlib import Path

# --- LLM ---------------------------------------------------------------------

# The model used by the app. Swap this value to compare models.
# gemma4:12b won the first comparison (eval/results/2026-11-10_1130): most
# usable questions; NorMistral copied the prompt example, qwen3.5:9b made
# more language errors.
MODEL = "gemma4:12b"

# Models compared in eval/compare_models.py.
CANDIDATE_MODELS = [
    "hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M",
    "qwen3.5:9b",
    "gemma4:12b",
]

# Generation needs some variety so the test doesn't repeat itself;
# grading must be as deterministic as possible.
GENERATION_TEMPERATURE = 0.7
GRADING_TEMPERATURE = 0.0

# How often an LLM call is retried when its output fails schema validation.
MAX_RETRIES = 3

# --- Correct-the-sentence questions and grading (src/grader.py) ----------------

# Every n-th question in a test is a correct-the-sentence question; the rest
# are multiple choice. Open answers carry more information (no guessing, an
# explained mistake), but each takes longer to answer and to grade.
CORRECTION_EVERY = 3

# A generated error may change at most this many words (word order errors
# move words around, so more than one word can differ).
MAX_CHANGED_WORDS = 3

# Each open answer is graded this many times; if the verdicts disagree the
# answer is flagged as inconsistent and doesn't count toward the rating.
CONSISTENCY_RUNS = 3
# Grading at temperature 0 would give the same verdict three times by
# construction, so the repeated grading uses a little randomness to show how
# stable a verdict really is.
CONSISTENCY_TEMPERATURE = 0.5

# --- Question checks (src/question_checks.py) ----------------------------------

# How many questions the generator may write before giving up, when a
# written question fails one of the content checks.
MAX_GENERATION_TRIES = 4

# A new sentence this similar to an earlier one (difflib ratio, 0–1) is a repeat.
SIMILARITY_THRESHOLD = 0.8

# Let the model judge every option of a finished question, and reject the
# question unless exactly the answer is judged correct. Catches wrong answer
# keys and questions with two right options, but adds an LLM call per question.
JUDGE_CHECK = True

# When no question can be generated for the preferred level and grammar area,
# the test loop tries this many (level, area) pairs in total before giving up.
MAX_FALLBACK_PAIRS = 3

# (level, area) pairs the model never managed to generate in the model
# comparison runs (docs/evaluation_log.md). The test skips them up front
# instead of spending ~25 s failing on them every time.
UNAVAILABLE_PAIRS = {("B1", "word_order")}

# A filled-in sentence shorter than this is treated as incomplete.
MIN_SENTENCE_WORDS = 4

# The spaCy pipeline used to check word classes.
SPACY_MODEL = "nb_core_news_sm"

# --- Test vocabulary ---------------------------------------------------------

LEVELS = ["A1", "A2", "B1", "B2"]
GRAMMAR_AREAS = ["word_order", "noun_gender", "verb_tense", "preposition"]

# The placeholder that marks the gap in a fill-in-the-blank sentence.
BLANK = "___"

# --- Rating (src/rating.py) ----------------------------------------------------

# Each CEFR level is split in three sub-levels. "Within one sub-level of the
# true level" (the proposal's success criterion) is measured on this scale.
SUB_LEVELS = [f"{level}{suffix}" for level in LEVELS for suffix in ("-", "", "+")]

# Every sub-level spans this many rating points, starting at 0 for A1-,
# so A1- is 0–100, A1 is 100–200, ..., B2+ is 1100–1200.
POINTS_PER_SUB_LEVEL = 100

# Where a learner without an earlier result starts.
START_SUB_LEVEL = "B1-"

# How quickly the chance of a right answer changes with the gap between the
# learner and the question (the Elo "scale"). With 200, a learner one full
# CEFR level (300 points) above a question knows the answer about 97% of the
# time, before the chance of guessing is added.
RATING_SCALE = 200

# How far one answer can move the rating. It starts large, so the first
# answers quickly find the right region, and shrinks with every answer down
# to K_MIN, so later answers fine-tune instead of jumping around.
# Tuned with eval/simulate_learners.py (see docs/evaluation_log.md): the first
# values (150 / 40, scale 300) moved too slowly, and B2 learners ended up
# within one sub-level in only 43% of the tests.
K_START = 250
K_MIN = 70
# After n answers the step size is K_START / (1 + K_DECAY * n), at least K_MIN.
K_DECAY = 0.25

# Stop condition: never more than MAX_QUESTIONS; stop earlier when, after at
# least MIN_QUESTIONS, the rating moved less than STABLE_RANGE points over the
# last STABLE_WINDOW answers.
MAX_QUESTIONS = 15
MIN_QUESTIONS = 8
STABLE_WINDOW = 5
STABLE_RANGE = 50

# Grammar areas are reported as a ranking with right/wrong counts, not as a
# "weak area" verdict: with about four multiple-choice answers per area, the
# simulation found weak areas can't be detected reliably (see
# docs/evaluation_log.md). The diagnosis comes from the mistakes themselves.

# --- Paths -------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LLM_LOG_PATH = PROJECT_ROOT / "logs" / "llm_calls.jsonl"
DB_PATH = PROJECT_ROOT / "data" / "level_test.db"
