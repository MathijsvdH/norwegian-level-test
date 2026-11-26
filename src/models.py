"""Pydantic schemas for everything the LLM produces.

The LLM's raw output is never trusted directly. Each response is parsed into
one of these models, and a response that fails validation is retried (see
`src.llm`). The schemas only enforce the *form* of a question (one gap, an
answer). Checks on its *content*, such as "exactly one option is correct",
live in `src.question_checks`, so each one can be counted separately in the
evaluation.

Fill-in-the-blank questions are multiple choice: an open gap often has
several correct answers (in "Vi går ___ fjellet", på, til and i all work),
and the learner can't know which one is meant. The options are grammatical
variants of one word, so the question tests grammar rather than vocabulary.
"""

import re
from typing import Literal, get_args

from pydantic import BaseModel, Field, create_model, field_validator

from src import config

Level = Literal["A1", "A2", "B1", "B2"]
GrammarArea = Literal["word_order", "noun_gender", "verb_tense", "preposition"]

# The Literal types and the config lists must describe the same values.
assert list(get_args(Level)) == config.LEVELS
assert list(get_args(GrammarArea)) == config.GRAMMAR_AREAS


def clean_text(value: str) -> str:
    """Collapse runs of whitespace into single spaces and strip the ends."""
    return " ".join(str(value).split())


class QuestionDraft(BaseModel):
    """A question as written by the LLM, before the options are put together.

    This is the schema sent to Ollama as the output format. Level, grammar
    area and topic are chosen before the call, so they are added afterwards
    in `Question` instead of trusting the model to echo them back. For noun
    gender and word order the wrong options are built in code, so the model
    leaves `distractors` empty there.
    """

    sentence: str = Field(description="Bokmål sentence with exactly one ___ gap.")
    answer: str = Field(description="The one correct answer for the gap.")
    distractors: list[str] = Field(description="Wrong options, or an empty list.")
    explanation: str = Field(description="One English sentence on the rule being tested.")

    @field_validator("sentence", mode="before")
    @classmethod
    def normalise_blank(cls, value: str) -> str:
        """Turn any run of 3+ underscores into the standard `___`.

        Models often write `____` or `_____`; that is the same gap, not an error.
        """
        return clean_text(re.sub(r"_{3,}", config.BLANK, str(value)))

    @field_validator("sentence")
    @classmethod
    def exactly_one_blank(cls, value: str) -> str:
        """A fill-in-the-blank question must have exactly one gap."""
        count = value.count(config.BLANK)
        if count != 1:
            raise ValueError(f"sentence must contain exactly one {config.BLANK}, found {count}")
        return value

    @field_validator("answer")
    @classmethod
    def answer_not_empty(cls, value: str) -> str:
        """The answer must contain at least one word."""
        value = clean_text(value)
        if not value:
            raise ValueError("answer is empty")
        return value

    @field_validator("distractors")
    @classmethod
    def clean_distractors(cls, value: list[str]) -> list[str]:
        """Strip whitespace and drop empty and duplicate distractors."""
        cleaned: list[str] = []
        for item in value:
            item = clean_text(item)
            if item and item.lower() not in (c.lower() for c in cleaned):
                cleaned.append(item)
        return cleaned


class CorrectionDraft(BaseModel):
    """A correct-the-sentence question as written by the LLM.

    The model writes a sentence with exactly one grammar error and the
    corrected version; the learner sees the first and has to produce the
    second (or another correct fix).
    """

    sentence_with_error: str = Field(description="Bokmål sentence with exactly one grammar error.")
    corrected_sentence: str = Field(description="The same sentence with only that error fixed.")
    explanation: str = Field(description="One English sentence on the error and the rule.")

    @field_validator("sentence_with_error", "corrected_sentence")
    @classmethod
    def clean(cls, value: str) -> str:
        """Collapse whitespace and require a non-empty sentence."""
        value = clean_text(value)
        if not value:
            raise ValueError("sentence is empty")
        return value


class Question(BaseModel):
    """A complete question, as shown to the learner.

    - multiple_choice: `sentence` has a gap, `options` holds the answer and
      the wrong options in display order, `answer` is the right option.
    - correct_sentence: `sentence` contains one error, `options` is empty,
      `answer` is the corrected sentence (one correct fix; others can be
      right too, which is why these answers go to the grader).
    """

    type: Literal["multiple_choice", "correct_sentence"] = "multiple_choice"
    level: Level
    grammar_area: GrammarArea
    sentence: str
    options: list[str] = Field(default_factory=list)
    answer: str
    explanation: str
    topic: str = Field(description="The topic the generator asked for.")
    model: str = Field(description="The LLM that generated the question, for evaluation.")


class SentencePairJudgement(BaseModel):
    """The LLM's check of a generated correction question."""

    error_sentence_is_correct: bool = Field(description="Is the sentence with the error correct Bokmål?")
    corrected_sentence_is_correct: bool = Field(description="Is the corrected sentence correct Bokmål?")


class Verdict(BaseModel):
    """The grader's judgement of one open answer, as returned by the LLM.

    `error_area` names the grammar area of the mistake that is left (or was
    made) when the answer is wrong, so mistakes can be counted per area.
    """

    correct: bool = Field(description="Is the learner's sentence a correct fix of the error?")
    error_area: GrammarArea | None = Field(description="Grammar area of the remaining mistake, or null if correct.")
    explanation: str = Field(description="One or two English sentences for the learner.")


def judge_schema(options: list[str]) -> type[BaseModel]:
    """Build the output schema for the one-right-answer judge.

    The judge may only name options that exist, so the allowed values are
    built from this question's options. Ollama turns the schema into a
    constraint on the output, so the model can't invent another answer.
    """
    option = Literal[tuple(options)]  # type: ignore[valid-type]
    return create_model(
        "JudgeVerdict",
        correct_options=(list[option], Field(description="Every option that gives a correct sentence.")),
    )
