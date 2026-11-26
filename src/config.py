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

# A filled-in sentence shorter than this is treated as incomplete.
MIN_SENTENCE_WORDS = 4

# The spaCy pipeline used to check word classes.
SPACY_MODEL = "nb_core_news_sm"

# --- Test vocabulary ---------------------------------------------------------

LEVELS = ["A1", "A2", "B1", "B2"]
GRAMMAR_AREAS = ["word_order", "noun_gender", "verb_tense", "preposition"]

# The placeholder that marks the gap in a fill-in-the-blank sentence.
BLANK = "___"

# --- Paths -------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LLM_LOG_PATH = PROJECT_ROOT / "logs" / "llm_calls.jsonl"
