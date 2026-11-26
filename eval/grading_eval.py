"""Grading accuracy: run the grader on hand-labelled answers and compare.

Reads `eval/grading_testset.json` (correct-the-sentence questions, each with
learner answers labelled correct or not), grades every answer with
`src.grader.grade` (which grades each open answer `config.CONSISTENCY_RUNS`
times), and reports:

- consistency: how many answers got the same verdict in every run
  (inconsistent ones don't count toward the rating, so they are left out of
  the accuracy figures and reported separately);
- accuracy on the consistent answers;
- false alarms: correct answers graded wrong, as a share of all correct
  answers. Reported separately because they are the worst error for a
  learner: being told a right answer is wrong;
- misses: wrong answers graded right, as a share of all wrong answers;
- the same figures for the answers that needed the LLM only (exact matches
  and unchanged answers are decided without it).

Writes `eval/results/grading_<timestamp>/summary.md` and `results.json`.

Usage (from the repo root):
    uv run python -m eval.grading_eval
    uv run python -m eval.grading_eval --limit 3   # quick check
"""

import argparse
import json
from dataclasses import asdict
from datetime import datetime

from src import config
from src.grader import grade
from src.models import Question

TESTSET = config.PROJECT_ROOT / "eval" / "grading_testset.json"
RESULTS_DIR = config.PROJECT_ROOT / "eval" / "results"


def load_items(limit: int | None) -> list[tuple[Question, dict]]:
    """(question, labelled answer) pairs from the test set."""
    data = json.loads(TESTSET.read_text(encoding="utf-8"))
    items = []
    for q in data["questions"]:
        question = Question(
            type="correct_sentence", level=q["level"], grammar_area=q["grammar_area"],
            sentence=q["sentence"], answer=q["answer"], explanation=q["explanation"],
            topic="testset", model="hand-written",
        )
        items += [(question, a) for a in q["answers"]]
    return items[:limit] if limit else items


def rates(records: list[dict]) -> dict:
    """Consistency, accuracy, false-alarm and miss rates for a set of graded answers."""
    consistent = [r for r in records if r["consistent"]]
    truly_right = [r for r in consistent if r["label"]]
    truly_wrong = [r for r in consistent if not r["label"]]
    share = lambda part, whole: f"{len(part)}/{len(whole)}" + (f" ({len(part) / len(whole):.0%})" if whole else "")
    return {
        "answers": len(records),
        "consistent": share(consistent, records),
        "accuracy": share([r for r in consistent if r["predicted"] == r["label"]], consistent),
        "false_alarms": share([r for r in truly_right if r["predicted"] is False], truly_right),
        "misses": share([r for r in truly_wrong if r["predicted"] is True], truly_wrong),
    }


def write_summary(path, records: list[dict], label_status: str) -> None:
    """The metrics and every disagreement with the labels, as Markdown."""
    lines = ["# Grading accuracy", "", f"Labels: {label_status}", "",
             "| Answers | Consistent | Accuracy | False alarms | Misses |", "|---|---|---|---|---|"]
    for name, subset in [("all", records), ("LLM-graded only", [r for r in records if r["method"] == "llm"])]:
        m = rates(subset)
        lines.append(f"| {name}: {m['answers']} | {m['consistent']} | {m['accuracy']} | {m['false_alarms']} | {m['misses']} |")
    lines += ["", "## Disagreements and inconsistent verdicts", ""]
    for r in records:
        if not r["consistent"] or r["predicted"] != r["label"]:
            status = "inconsistent" if not r["consistent"] else f"graded {r['predicted']}, labelled {r['label']}"
            lines.append(f"- **{r['id']}** ({status}): {r['answer']}  \n  _{r['note']}_  \n  Grader: {r['explanation']}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    """Grade every labelled answer and write the results."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, help="only grade the first N answers")
    args = parser.parse_args()

    records = []
    for question, labelled in load_items(args.limit):
        result = grade(question, labelled["text"])
        records.append({
            "id": labelled["id"], "answer": labelled["text"], "label": labelled["correct"],
            "note": labelled["note"], "predicted": result.correct, **asdict(result),
        })
        mark = "?" if result.correct is None else ("ok" if result.correct == labelled["correct"] else "WRONG")
        print(f"{labelled['id']:<5} {result.method:<9} label={labelled['correct']!s:<5} graded={result.correct!s:<5} {mark}")

    run_dir = RESULTS_DIR / f"grading_{datetime.now():%Y-%m-%d_%H%M}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    label_status = json.loads(TESTSET.read_text(encoding="utf-8")).get("label_status", "")
    write_summary(run_dir / "summary.md", records, label_status)
    print("\n" + "\n".join(f"{k}: {v}" for k, v in rates(records).items()))
    print(f"\nResults in {run_dir}")


if __name__ == "__main__":
    main()
