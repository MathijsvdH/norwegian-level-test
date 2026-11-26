"""The adaptive test as a LangGraph loop.

    start → generate → ask → grade → update ─┬─→ generate (next question)
                                             └─→ finish   (stop condition met)

- start:    find or create the user, start from their last rating (or B1-)
- generate: pick the best (level, grammar area) for the current rating and
            generate a checked question; fall back to the next pair if none
            can be made
- ask:      pause the graph with `interrupt` until the learner answers; the
            Streamlit app resumes it with the chosen option
- grade:    multiple choice, so the answer is simply right or wrong
- update:   update the rating, store the answer, decide whether to stop
- finish:   build the result (level, area ranking, mistakes) and store it

The test is a loop with state and a stop condition rather than a linear
chain, which is why it is a graph. The state holds only plain data (the
rating as a dict, the question as a dict), so LangGraph's checkpointer can
store it between the learner's answers.
"""

import uuid
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from src import config, db
from src.generator import QuestionGenerationError, generate_question
from src.rating import LearnerRating


class TestState(TypedDict, total=False):
    """Everything the loop needs between steps."""

    user_name: str
    user_id: int
    session_id: int
    rating: dict  # LearnerRating.to_dict()
    question: dict | None  # Question.model_dump() of the current question
    chosen: str | None
    correct: bool | None
    asked: list[str]  # sentences asked so far, so the generator avoids repeats
    answers: list[dict]  # one entry per answered question, for the result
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
    order did in every model comparison), so only `config.MAX_FALLBACK_PAIRS`
    pairs are tried before the test ends with an error.
    """
    rating = LearnerRating.from_dict(state["rating"])
    candidates = [pair for pair in rating.next_candidates() if pair not in config.UNAVAILABLE_PAIRS]
    for level, area in candidates[: config.MAX_FALLBACK_PAIRS]:
        try:
            generation = generate_question(level, area, earlier=state["asked"])
        except QuestionGenerationError:
            continue
        return {"question": generation.question.model_dump(), "chosen": None, "correct": None}
    return {"question": None, "error": "No question could be generated. Is Ollama running?"}


def ask(state: TestState) -> TestState:
    """Pause until the learner picks an option; the app resumes with the choice."""
    chosen = interrupt({"question": state["question"], "number": len(state["answers"]) + 1})
    return {"chosen": chosen}


def grade(state: TestState) -> TestState:
    """A multiple-choice answer is right exactly when it is the answer key."""
    return {"correct": state["chosen"] == state["question"]["answer"]}


def update(state: TestState) -> TestState:
    """Update the rating with the answer and store it."""
    question = state["question"]
    rating = LearnerRating.from_dict(state["rating"])
    before = rating.overall.value
    rating.record(question["level"], question["grammar_area"], state["correct"], len(question["options"]))
    db.save_answer(
        state["session_id"], rating.n_answers, question, state["chosen"], state["correct"],
        before, rating.overall.value,
    )
    answer = {
        "sentence": question["sentence"],
        "grammar_area": question["grammar_area"],
        "level": question["level"],
        "chosen": state["chosen"],
        "answer": question["answer"],
        "correct": state["correct"],
        "explanation": question["explanation"],
    }
    return {
        "rating": rating.to_dict(),
        "asked": [*state["asked"], question["sentence"]],
        "answers": [*state["answers"], answer],
    }


def finish(state: TestState) -> TestState:
    """Build the result: level, area ranking with counts, and the mistakes."""
    summary = LearnerRating.from_dict(state["rating"]).summary()
    summary["mistakes"] = [a for a in state["answers"] if not a["correct"]]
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
    """Turn a graph run's output into what the UI shows next: a question or the result."""
    if output.get("__interrupt__"):
        return output["__interrupt__"][0].value
    return {"result": output["result"]}


def start_test(graph, user_name: str) -> tuple[dict, dict]:
    """Start a test; returns the thread config (keep it for `answer`) and the first step."""
    thread = {"configurable": {"thread_id": str(uuid.uuid4())}}
    return thread, _step(graph.invoke({"user_name": user_name}, thread))


def answer(graph, thread: dict, chosen: str) -> dict:
    """Send the learner's choice; returns the next question or the result."""
    return _step(graph.invoke(Command(resume=chosen), thread))
