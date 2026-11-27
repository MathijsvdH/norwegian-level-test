"""Streamlit app: the test screen and the result dashboard.

Run from the repo root:
    uv run python -m streamlit run app.py

The app is a thin layer over the LangGraph loop in `src.graph`: it starts a
test, shows each question the graph pauses on, sends the chosen option back,
and shows the result when the graph finishes. Streamlit reruns this script
on every click, so everything that must survive a click lives in
`st.session_state`:

- thread:   the LangGraph thread of the running test
- step:     what the graph returned last (a question or the result)
- feedback: the learner's last answer, shown while the next question is made
- pending:  the graph's next step, generated while the feedback is shown
- prefetch: the first question, generated in the background while the
            learner types their name
"""

from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from src import config, db
from src.graph import answer, build_graph, first_question, start_test

AREA_NAMES = {
    "word_order": "Word order (V2)",
    "noun_gender": "Noun gender and agreement",
    "verb_tense": "Verb tenses",
    "preposition": "Prepositions",
}

st.set_page_config(page_title="Norwegian level test", page_icon="🇳🇴", layout="centered")


@st.cache_resource
def get_graph():
    """One compiled graph for the app; each test runs in its own thread."""
    return build_graph()


@st.cache_resource
def get_executor() -> ThreadPoolExecutor:
    """A background worker for generating the first question ahead of time."""
    return ThreadPoolExecutor(max_workers=2)


def reset() -> None:
    """Forget the current test, back to the start screen."""
    for key in ("thread", "step", "feedback", "pending", "prefetch"):
        st.session_state.pop(key, None)


def show_sentence(sentence: str) -> None:
    """Show the question sentence with the gap as a visible line."""
    gap = r"\_\_\_\_\_"  # escaped, or Markdown would read the underscores as emphasis
    st.markdown("### " + sentence.replace(config.BLANK, gap))


# --- Screens -------------------------------------------------------------------


def start_screen() -> None:
    """Ask for a name, show earlier results, and start a test."""
    st.title("Norwegian level test")
    st.write(
        "An adaptive grammar test for Norwegian (Bokmål). It estimates your level from A1 to B2 "
        f"in up to {config.MAX_QUESTIONS} multiple-choice questions, adjusting the difficulty to your answers."
    )
    # Start making the first question right away, while the learner types.
    if "prefetch" not in st.session_state:
        st.session_state.prefetch = get_executor().submit(first_question)

    name = st.text_input("Your name", placeholder="Used to keep your results, no account needed")
    if name.strip():
        history = db.user_history(db.get_or_create_user(name))
        if history:
            st.caption(f"Earlier results: {' → '.join(h['sub_level'] for h in history)}. "
                       "The test starts from your last level.")
    # The button stays enabled: the name typed so far is sent along with the
    # click, so there's no need to press Enter first.
    if st.button("Start test", type="primary"):
        if not name.strip():
            st.warning("Type your name first.")
            return
        st.session_state.user_id = db.get_or_create_user(name)
        with st.spinner("Preparing your first question…"):
            try:
                prefetched = st.session_state.pop("prefetch").result()
            except Exception:  # a failed background run: the test generates its own
                prefetched = None
            st.session_state.thread, st.session_state.step = start_test(get_graph(), name.strip(), prefetched)
        st.rerun()


def question_screen(step: dict) -> None:
    """Show the current question and send the learner's answer to the graph."""
    question = step["question"]
    st.progress(min(step["number"] / config.MAX_QUESTIONS, 1.0),
                text=f"Question {step['number']} of up to {config.MAX_QUESTIONS}")
    st.caption(AREA_NAMES[question["grammar_area"]])
    if question["type"] == "correct_sentence":
        correction_form(step)
        return
    show_sentence(question["sentence"])
    with st.form(f"question-{step['number']}"):
        chosen = st.radio("Choose the right option", question["options"], index=None)
        if st.form_submit_button("Answer", type="primary") and chosen is not None:
            st.session_state.feedback = {
                "type": "multiple_choice",
                "chosen": chosen,
                "answer": question["answer"],
                "correct": chosen == question["answer"],
                "explanation": question["explanation"],
                "sentence": question["sentence"],
            }
            st.rerun()


def correction_form(step: dict) -> None:
    """A correct-the-sentence question: the learner edits the sentence."""
    question = step["question"]
    st.write("This sentence contains one grammar error. Correct it.")
    st.markdown(f"### {question['sentence']}")
    with st.form(f"question-{step['number']}"):
        text = st.text_area("Your corrected sentence", value=question["sentence"], height=80)
        if st.form_submit_button("Answer", type="primary"):
            st.session_state.feedback = {
                "type": "correct_sentence",
                "chosen": text.strip(),
                "answer": question["answer"],
                "sentence": question["sentence"],
            }
            st.rerun()


def correction_feedback(fb: dict) -> None:
    """Grade an open answer (via the graph) and show the verdict.

    The verdict comes from the grader inside the graph, so the next question
    is generated in the same call; the spinner covers both.
    """
    st.markdown(f"### {fb['sentence']}")
    st.write(f"Your answer: **{fb['chosen']}**")
    if "pending" not in st.session_state:
        with st.spinner("Checking your answer and preparing the next question…"):
            st.session_state.pending = answer(get_graph(), st.session_state.thread, fb["chosen"])
    last = st.session_state.pending["last"]
    if last["correct"] is True:
        st.success("Right!" if fb["chosen"].rstrip(".!? ").lower() == fb["answer"].rstrip(".!? ").lower()
                   else f"Right! Another correct version: **{fb['answer']}**")
    elif last["correct"] is False:
        st.error(f"Not quite. A correct version: **{fb['answer']}**")
    else:
        st.warning(f"Unsure. A correct version: **{fb['answer']}**")
    st.info(last["explanation"])


def feedback_screen() -> None:
    """Show whether the answer was right, while the next question is generated."""
    fb = st.session_state.feedback
    if fb["type"] == "correct_sentence":
        correction_feedback(fb)
        next_button()
        return
    show_sentence(fb["sentence"])
    if fb["correct"]:
        st.success(f"Right: **{fb['answer']}**")
    else:
        st.error(f"Not quite. You chose **{fb['chosen']}**; the right answer is **{fb['answer']}**.")
    st.info(fb["explanation"])

    if "pending" not in st.session_state:
        with st.spinner("Preparing the next question…"):
            st.session_state.pending = answer(get_graph(), st.session_state.thread, fb["chosen"])
    next_button()


def next_button() -> None:
    """Continue to the next question (or the result) prepared during the feedback."""
    label = "See your result" if "result" in st.session_state.pending else "Next question"
    if st.button(label, type="primary"):
        st.session_state.step = st.session_state.pop("pending")
        st.session_state.pop("feedback")
        st.rerun()


def result_screen(result: dict) -> None:
    """The result dashboard: level, grammar areas, mistakes and progress."""
    st.title("Your result")
    if result.get("error"):
        st.warning(result["error"])

    col1, col2, col3 = st.columns(3)
    col1.metric("Estimated level", result["sub_level"])
    col2.metric("Rating", result["rating"], help="0–1200; every sub-level spans 100 points.")
    col3.metric("Right answers", f"{result['n_correct']} / {result['n_answers']}")

    st.subheader("Grammar areas")
    st.caption(
        "From weakest to strongest in this test. Each area had only a few questions, "
        "so treat this as an indication. Your mistakes below say more."
    )
    rows = [
        {
            "Area": AREA_NAMES[area],
            "Right": f"{result['areas'][area]['n_correct']} / {result['areas'][area]['n_answers']}",
            "Rating": result["areas"][area]["rating"],
        }
        for area in result["area_ranking"]
    ]
    st.dataframe(rows, hide_index=True, width="stretch")

    st.subheader("Your mistakes")
    if not result["mistakes"]:
        st.write("No mistakes. Well done!")
    for m in result["mistakes"]:
        area = AREA_NAMES[m.get("error_area") or m["grammar_area"]]
        with st.expander(f"{area} ({m['level']}): {m['sentence']}"):
            if m.get("type") == "correct_sentence":
                st.write(f"You wrote **{m['chosen']}**; a correct version is **{m['answer']}**.")
            else:
                st.write(f"You chose **{m['chosen']}**; the right answer is **{m['answer']}**.")
            st.write(m["explanation"])
    if result.get("uncertain"):
        st.caption(f"{result['uncertain']} answer(s) couldn't be graded consistently and "
                   "don't count toward your level.")

    history = db.user_history(st.session_state.user_id)
    if len(history) > 1:
        st.subheader("Your progress")
        st.line_chart({"Rating": [h["final_rating"] for h in history]}, y_label="Rating", x_label="Test")

    if st.button("Take the test again", type="primary"):
        reset()
        st.rerun()


# --- Main ----------------------------------------------------------------------

if "thread" not in st.session_state:
    start_screen()
elif "feedback" in st.session_state:
    feedback_screen()
elif "result" in st.session_state.step:
    result_screen(st.session_state.step["result"])
else:
    question_screen(st.session_state.step)
