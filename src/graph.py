"""The adaptive test as a LangGraph loop.

    start → generate → ask → grade → update ─┬─→ generate (next question)
                                             └─→ finish   (stop condition met)

- start:    find or create the user, start from their last rating (or B1-)
- generate: pick the best (level, grammar area) for the current rating and
            generate a checked question; every `config.CORRECTION_EVERY`-th
            question is correct-the-sentence, the rest multiple choice; fall
            back to the next pair if no question can be made
- ask:      pause the graph with `interrupt` until the learner answers; the
            Streamlit app resumes it with the answer
- grade:    multiple choice is right exactly when it is the answer key; an
            open answer goes to the spaCy + LLM grader (`src.grader`)
- update:   update the rating (not for inconsistent verdicts), store the
            answer, decide whether to stop
- finish:   build the result (level, area ranking, mistakes) and store it

The test is a loop with state and a stop condition rather than a linear
chain, which is why it is a graph. The state holds only plain data (the
rating as a dict, the question as a dict), so LangGraph's checkpointer can
store it between the learner's answers.
"""

import uuid
from dataclasses import asdict
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from src import config, db
from src.generator import QuestionGenerationError, generate_correction, generate_question
from src.grader import grade as grade_open_answer
from src.models import Question
from src.rating import LearnerRating


class TestState(TypedDict, total=False):
    """Everything the loop needs between steps."""

    user_name: str
    prefetched: dict | None  # a first question generated before the test started
    user_id: int
    session_id: int
    rating: dict  # LearnerRating.to_dict()
    question: dict | None  # Question.model_dump() of the current question
    chosen: str | None  # the learner's answer: an option, or a corrected sentence
    grading: dict | None  # how the answer was graded (see `grade`)
    asked: list[str]  # sentences asked so far, so the generator avoids repeats
    answers: list[dict]  # one entry per answered question, for feedback and the result
    result: dict | None
    error: str | None


# --- Nodes ---------------------------------------------------------------------


def start(state: TestState) -> TestState:
    """Find or create the user and open a new session at their last rating."""
    user_id = db.get_or_create_user(state["user_name"])
    rating = LearnerRating.start(db.last_rating(user_id))
    session_id = db.start_session(user_id, rating.overall.value)
    return {
        "user_id": user_id,
        "session_id": session_id,
        "rating": rating.to_dict(),
        "asked": [],
        "answers": [],
        "error": None,
    }


def generate(state: TestState) -> TestState:
    """Generate the next question, trying fallback (level, area) pairs if needed.

    Generation takes several seconds, and a pair can fail completely (B1 word
    order did in every model comparison), so known-bad pairs are skipped and
    only `config.MAX_FALLBACK_PAIRS` pairs are tried before the test ends
    with an error.
    """
    if state.get("prefetched") and not state["answers"]:
        # The app generated the first question while the learner typed their
        # name, so the test can start without waiting.
        return {"question": state["prefetched"], "prefetched": None, "chosen": None, "grading": None}
    rating = LearnerRating.from_dict(state["rating"])
    number = len(state["answers"]) + 1
    make = generate_correction if number % config.CORRECTION_EVERY == 0 else generate_question
    candidates = [pair for pair in rating.next_candidates() if pair not in config.UNAVAILABLE_PAIRS]
    for level, area in candidates[: config.MAX_FALLBACK_PAIRS]:
        try:
            generation = make(level, area, earlier=state["asked"])
        except QuestionGenerationError:
            continue
        return {"question": generation.question.model_dump(), "chosen": None, "grading": None}
    return {"question": None, "error": "No question could be generated. Is Ollama running?"}


def ask(state: TestState) -> TestState:
    """Pause until the learner answers; the app resumes with the answer.

    The pause also hands the app the previous answer's grading, because an
    open answer's verdict is only known after the graph has graded it.
    """
    last = state["answers"][-1] if state["answers"] else None
    chosen = interrupt({"question": state["question"], "number": len(state["answers"]) + 1, "last": last})
    return {"chosen": chosen}


def grade(state: TestState) -> TestState:
    """Grade the answer.

    Multiple choice: right exactly when it is the answer key. Correct the
    sentence: the spaCy + LLM grader; `correct` is None when its verdicts
    disagreed.
    """
    question = Question(**state["question"])
    if question.type == "multiple_choice":
        correct = state["chosen"] == question.answer
        return {"grading": {"correct": correct, "consistent": True, "method": "option",
                            "explanation": question.explanation,
                            "error_area": None if correct else question.grammar_area}}
    return {"grading": asdict(grade_open_answer(question, state["chosen"]))}


def update(state: TestState) -> TestState:
    """Update the rating with the answer and store it.

    An inconsistent open-answer verdict is stored but doesn't move the rating.
    """
    question, grading = state["question"], state["grading"]
    rating = LearnerRating.from_dict(state["rating"])
    before = rating.overall.value
    if grading["correct"] is not None:
        rating.record(question["level"], question["grammar_area"], grading["correct"], len(question["options"]))
    db.save_answer(
        state["session_id"], len(state["answers"]) + 1, question, state["chosen"], grading["correct"],
        before, rating.overall.value, grading,
    )
    answer = {
        "type": question["type"],
        "sentence": question["sentence"],
        "grammar_area": question["grammar_area"],
        "level": question["level"],
        "chosen": state["chosen"],
        "answer": question["answer"],
        "correct": grading["correct"],
        "consistent": grading["consistent"],
        "error_area": grading["error_area"],
        "explanation": grading["explanation"],
    }
    return {
        "rating": rating.to_dict(),
        "asked": [*state["asked"], question["sentence"]],
        "answers": [*state["answers"], answer],
    }


def finish(state: TestState) -> TestState:
    """Build the result: level, area ranking with counts, mistakes, and uncertain verdicts."""
    summary = LearnerRating.from_dict(state["rating"]).summary()
    summary["mistakes"] = [a for a in state["answers"] if a["correct"] is False]
    summary["uncertain"] = sum(a["correct"] is None for a in state["answers"])
    summary["error"] = state.get("error")
    db.finish_session(state["session_id"], summary)
    return {"result": summary}


# --- Routing -------------------------------------------------------------------


def after_generate(state: TestState) -> str:
    """Ask the question, or finish when none could be generated."""
    return "ask" if state.get("question") else "finish"


def after_update(state: TestState) -> str:
    """Continue with the next question until the stop condition is met."""
    return "finish" if LearnerRating.from_dict(state["rating"]).should_stop() else "generate"


def build_graph():
    """Compile the test loop with an in-memory checkpointer (needed for `interrupt`)."""
    graph = StateGraph(TestState)
    for name, node in [("start", start), ("generate", generate), ("ask", ask),
                       ("grade", grade), ("update", update), ("finish", finish)]:
        graph.add_node(name, node)
    graph.add_edge(START, "start")
    graph.add_edge("start", "generate")
    graph.add_conditional_edges("generate", after_generate, ["ask", "finish"])
    graph.add_edge("ask", "grade")
    graph.add_edge("grade", "update")
    graph.add_conditional_edges("update", after_update, ["generate", "finish"])
    graph.add_edge("finish", END)
    return graph.compile(checkpointer=InMemorySaver())


# --- Driving the graph from the UI ---------------------------------------------


def _step(output: dict) -> dict:
    """Turn a graph run's output into what the UI shows next.

    Either {"question", "number", "last"} while the test runs, or
    {"result", "last"} when it has finished. "last" is the grading of the
    answer just given.
    """
    if output.get("__interrupt__"):
        return output["__interrupt__"][0].value
    answers = output.get("answers") or []
    return {"result": output["result"], "last": answers[-1] if answers else None}


def first_question() -> dict | None:
    """Generate the question a new test starts with, before the test exists.

    The app calls this in the background as soon as the start screen opens
    (like a mail app loading your inbox while you type your password). It
    uses the default start level, so a returning learner with another level
    gets one question at B1 first; the rating corrects for that after one
    answer. Returns None if no question could be made.
    """
    rating = LearnerRating.start()
    candidates = [pair for pair in rating.next_candidates() if pair not in config.UNAVAILABLE_PAIRS]
    for level, area in candidates[: config.MAX_FALLBACK_PAIRS]:
        try:
            return generate_question(level, area).question.model_dump()
        except QuestionGenerationError:
            continue
    return None


def start_test(graph, user_name: str, prefetched: dict | None = None) -> tuple[dict, dict]:
    """Start a test; returns the thread config (keep it for `answer`) and the first step.

    `prefetched` is a first question from `first_question`, if the app made one.
    """
    thread = {"configurable": {"thread_id": str(uuid.uuid4())}}
    return thread, _step(graph.invoke({"user_name": user_name, "prefetched": prefetched}, thread))


def answer(graph, thread: dict, chosen: str) -> dict:
    """Send the learner's answer; returns the next question or the result."""
    return _step(graph.invoke(Command(resume=chosen), thread))
