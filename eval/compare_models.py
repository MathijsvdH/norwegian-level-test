"""Compare candidate LLMs on question generation.

Generates one checked fill-in-the-blank question for every level × grammar
area (4 × 4 = 16 per model) with each model in `config.CANDIDATE_MODELS`, then
writes:

- `generated_questions_<model>.json`: every question or failure, with timing,
  LLM calls and the rejected questions with the check that rejected them
- `question_check.md`: summary tables plus one table of all questions with
  empty columns for the hand check (correct Norwegian? one right answer?
  right level?)

Topic choices are seeded per level × area, so every model gets the same
topic for the same question and the comparison is fair. Each run gets its
own timestamped folder under `eval/results/`, so a table that has already
been checked by hand is never overwritten.

Usage (from the repo root):
    uv run python -m eval.compare_models
    uv run python -m eval.compare_models --models qwen3.5:9b gemma4:12b
"""

import argparse
import json
import random
import re
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import ollama

from src import config
from src.generator import QuestionGenerationError, generate_question

RESULTS_DIR = config.PROJECT_ROOT / "eval" / "results"

CHECK_COLUMNS = ["Correct Norwegian?", "One right answer?", "Right level?"]

# Seed for the topic choices; change it to get a different set of topics.
SEED = 2026


def installed_models() -> set[str]:
    """Names of the models Ollama has downloaded."""
    return {m.model for m in ollama.list().models}


def warm_up(model: str) -> None:
    """Load the model into memory so loading time doesn't count as generation time."""
    ollama.generate(model=model, prompt="", keep_alive="10m")


def run_model(model: str, seed: int = SEED) -> list[dict]:
    """Generate one question per level × area with `model`; return one record per question.

    A failed generation is recorded rather than raised, so one bad model
    doesn't stop the comparison.
    """
    records = []
    asked: list[str] = []
    for level in config.LEVELS:
        for area in config.GRAMMAR_AREAS:
            rng = random.Random(f"{seed}-{level}-{area}")
            start = time.perf_counter()
            record = {"model": model, "level": level, "grammar_area": area}
            try:
                gen = generate_question(level, area, model=model, earlier=asked, rng=rng)
                asked.append(gen.question.sentence)
                record |= {
                    "ok": True,
                    "llm_calls": gen.llm_calls,
                    "rejections": gen.rejections,
                    "question": gen.question.model_dump(),
                }
            except QuestionGenerationError as exc:
                record |= {"ok": False, "llm_calls": exc.llm_calls, "rejections": exc.rejections}
            record["seconds"] = round(time.perf_counter() - start, 1)
            status = record["question"]["sentence"] if record["ok"] else "FAILED"
            rejected = ", ".join(r["check"] for r in record["rejections"])
            print(f"  {level} {area:<12} {record['seconds']:>5}s  {status}" + (f"  [rejected: {rejected}]" if rejected else ""))
            records.append(record)
    return records


def summarise(model: str, records: list[dict]) -> dict:
    """Reliability and speed figures for one model, plus rejections per check."""
    n = len(records)
    return {
        "model": model,
        "valid": sum(r["ok"] for r in records),
        "total": n,
        "avg_llm_calls": round(sum(r["llm_calls"] for r in records) / n, 2),
        "avg_seconds": round(sum(r["seconds"] for r in records) / n, 1),
        "rejections": Counter(rej["check"] for r in records for rej in r["rejections"]),
    }


def md_cell(text: str) -> str:
    """Make text safe for a Markdown table cell."""
    return text.replace("|", "\\|").replace("\n", " ")


def write_check_table(path: Path, summaries: list[dict], records: list[dict]) -> None:
    """Write the summaries and the hand-check table as Markdown."""
    lines = [
        "# Generated question check",
        "",
        "| Model | Passed checks | Avg LLM calls | Avg seconds |",
        "|---|---|---|---|",
    ]
    for s in summaries:
        lines.append(f"| {s['model']} | {s['valid']}/{s['total']} | {s['avg_llm_calls']} | {s['avg_seconds']} |")

    checks = sorted({check for s in summaries for check in s["rejections"]})
    if checks:
        lines += ["", "Rejected questions per check:", ""]
        lines.append("| Model | " + " | ".join(checks) + " |")
        lines.append("|" + "---|" * (len(checks) + 1))
        for s in summaries:
            lines.append(f"| {s['model']} | " + " | ".join(str(s["rejections"][c]) for c in checks) + " |")

    header = ["Model", "Level", "Area", "Topic", "Sentence", "Options", "Answer", *CHECK_COLUMNS]
    lines += ["", "Fill in the last three columns with y/n.", ""]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "---|" * len(header))
    for r in records:
        if r["ok"]:
            q = r["question"]
            cells = [q["topic"], q["sentence"], " / ".join(q["options"]), q["answer"]]
        else:
            cells = ["", "FAILED", "", ""]
        row = [r["model"], r["level"], r["grammar_area"], *cells, "", "", ""]
        lines.append("| " + " | ".join(md_cell(c) for c in row) + " |")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    """Run the comparison for the chosen models and write the results."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--models", nargs="+", default=config.CANDIDATE_MODELS)
    parser.add_argument(
        "--seed", type=int, default=SEED,
        help="topic seed; keep the default to compare with earlier runs, change it to test on new topics",
    )
    args = parser.parse_args()

    run_dir = RESULTS_DIR / (datetime.now().strftime("%Y-%m-%d_%H%M") + f"_seed{args.seed}")

    available = installed_models()
    summaries, all_records = [], []
    for model in args.models:
        if model not in available:
            print(f"\n{model}: not installed, skipped (run `ollama pull {model}`)")
            continue
        print(f"\n{model}")
        warm_up(model)
        records = run_model(model, args.seed)
        safe_name = re.sub(r"[^A-Za-z0-9.]+", "_", model)
        # Created again before every write: a run takes minutes, and the
        # folder may have been moved or cleaned up in the meantime.
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / f"generated_questions_{safe_name}.json").write_text(
            json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        summaries.append(summarise(model, records))
        all_records += records

    if not summaries:
        print("No models were run.")
        return

    run_dir.mkdir(parents=True, exist_ok=True)
    write_check_table(run_dir / "question_check.md", summaries, all_records)
    print("\nModel                                              passed  calls  seconds  rejections")
    for s in summaries:
        rejections = ", ".join(f"{c}={n}" for c, n in s["rejections"].most_common())
        print(f"{s['model']:<50} {s['valid']:>2}/{s['total']}  {s['avg_llm_calls']:>5}  {s['avg_seconds']:>7}  {rejections}")
    print(f"\nResults in {run_dir}")


if __name__ == "__main__":
    main()
