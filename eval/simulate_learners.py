"""Simulated learners: does the rating find a known level within 15 questions?

The proposal's success criterion is "the level estimate within one sub-level
of the true level after 15 questions". This script tests the rating in
`src.rating` against simulated learners whose true level is known, without
the LLM or the UI, so thousands of tests run in seconds.

How a simulated learner answers: it answers a question correctly with the
same probability the rating model assumes (Elo curve plus guessing). That
would make the test circular, so two things are deliberately made harder
than the model assumes:
- a question's real difficulty differs from its intended level by random
  noise (standard deviation `DIFFICULTY_NOISE` points), because generated
  questions don't always hit their level;
- B1 word order questions are unavailable, as in every model comparison run,
  so the test has to fall back to other questions.

What is measured, per true CEFR level (A2, B1, B2; the true rating is drawn
uniformly within the level):
- how often the final estimate is within one sub-level of the true level;
- how many questions the test used (it may stop early);
- the error after each question (the convergence plot, tests run to 15);
- for learners with one weak grammar area (`WEAK_AREA_GAP` points lower):
  how often that area comes out lowest in the area ranking (chance: 25%),
  and how often it is among the lowest two (chance: 50%).

The learners here are a model of learners, not real ones; LLM-simulated
learners answering real questions are a later step.

Usage (from the repo root):
    uv run python -m eval.simulate_learners
    uv run python -m eval.simulate_learners --runs 2000 --seed 1
"""

import argparse
import random
import statistics
from dataclasses import dataclass
from datetime import datetime

import matplotlib

matplotlib.use("Agg")  # write files only, no window
import matplotlib.pyplot as plt

from src import config
from src.rating import LearnerRating, expected_score, level_difficulty, sub_level

RESULTS_DIR = config.PROJECT_ROOT / "eval" / "results"

TRUE_LEVELS = ["A2", "B1", "B2"]
DIFFICULTY_NOISE = 100
WEAK_AREA_GAP = 200
UNAVAILABLE = config.UNAVAILABLE_PAIRS

# Light-mode categorical series colours and chart tokens (dataviz reference palette).
SERIES_COLORS = {"A2": "#2a78d6", "B1": "#eb6834", "B2": "#1baf7a"}
SURFACE = "#fcfcfb"
TEXT_PRIMARY = "#0b0b0b"
TEXT_MUTED = "#6b6a64"
GRID = "#e4e3de"


def n_options(grammar_area: str) -> int:
    """Number of answer options per question, as the generator builds them."""
    return 2 if grammar_area == "word_order" else 4


@dataclass
class SimLearner:
    """A learner with a known true rating, optionally weaker in one grammar area."""

    true_rating: float
    weak_area: str | None = None

    def area_rating(self, grammar_area: str) -> float:
        """The learner's true rating in one grammar area."""
        return self.true_rating - (WEAK_AREA_GAP if grammar_area == self.weak_area else 0)

    def answers_correctly(self, level: str, grammar_area: str, rng: random.Random) -> bool:
        """Answer one question; the question's real difficulty includes noise."""
        difficulty = level_difficulty(level) + rng.gauss(0, DIFFICULTY_NOISE)
        p = expected_score(self.area_rating(grammar_area), difficulty, n_options(grammar_area))
        return rng.random() < p


def run_test(learner: SimLearner, rng: random.Random, early_stop: bool) -> LearnerRating:
    """Run one adaptive test the way the app will: choose, answer, update, stop?"""
    rating = LearnerRating.start()
    while True:
        if early_stop and rating.should_stop():
            break
        if rating.n_answers >= config.MAX_QUESTIONS:
            break
        level, area = next(c for c in rating.next_candidates() if c not in UNAVAILABLE)
        rating.record(level, area, learner.answers_correctly(level, area, rng), n_options(area))
    return rating


def sub_level_error(estimate: float, true_rating: float) -> int:
    """Distance between estimate and truth, in sub-levels."""
    return abs(config.SUB_LEVELS.index(sub_level(estimate)) - config.SUB_LEVELS.index(sub_level(true_rating)))


def random_learner(level: str, rng: random.Random, weak: bool) -> SimLearner:
    """A learner whose true rating is uniform within `level`, with or without a weak area."""
    low = config.SUB_LEVELS.index(f"{level}-") * config.POINTS_PER_SUB_LEVEL
    true_rating = rng.uniform(low, low + 3 * config.POINTS_PER_SUB_LEVEL)
    return SimLearner(true_rating, rng.choice(config.GRAMMAR_AREAS) if weak else None)


def simulate(runs: int, seed: int) -> dict:
    """Run all simulations and collect the metrics per true level."""
    rng = random.Random(seed)
    results = {}
    for level in TRUE_LEVELS:
        within, used, curves = [], [], [[] for _ in range(config.MAX_QUESTIONS + 1)]
        lowest, lowest_two = [], []
        for _ in range(runs):
            # The real test, with early stopping.
            learner = random_learner(level, rng, weak=False)
            test = run_test(learner, rng, early_stop=True)
            within.append(sub_level_error(test.overall.value, learner.true_rating) <= 1)
            used.append(test.n_answers)

            # Always 15 questions, for the convergence curve.
            full = run_test(learner, rng, early_stop=False)
            for i, value in enumerate(full.history):
                curves[i].append(sub_level_error(value, learner.true_rating))

            # A learner with one weak area: where does it end up in the ranking?
            weak_learner = random_learner(level, rng, weak=True)
            ranking = run_test(weak_learner, rng, early_stop=True).area_ranking()
            lowest.append(ranking[:1] == [weak_learner.weak_area])
            lowest_two.append(weak_learner.weak_area in ranking[:2])

        results[level] = {
            "within_one": sum(within) / runs,
            "avg_questions": statistics.mean(used),
            "mean_error_per_question": [statistics.mean(c) for c in curves],
            "within_one_per_question": [sum(e <= 1 for e in c) / len(c) for c in curves],
            "weak_lowest": sum(lowest) / runs,
            "weak_lowest_two": sum(lowest_two) / runs,
        }
    return results


def _label_line_ends(ax, x_end: float, ends: dict[str, float], min_gap: float) -> None:
    """Write each line's name at its end, pushed apart when lines end close together."""
    placed: list[float] = []
    for level, y in sorted(ends.items(), key=lambda item: item[1]):
        y_label = max(y, placed[-1] + min_gap) if placed else y
        placed.append(y_label)
        ax.annotate(level, (x_end, y), xytext=(x_end + 0.3, y_label), textcoords="data",
                    va="center", color=TEXT_PRIMARY, fontsize=9)


def plot(results: dict, path) -> None:
    """Two small multiples: mean error and share within one sub-level, per question."""
    x = list(range(config.MAX_QUESTIONS + 1))
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), facecolor=SURFACE)
    panels = [
        ("mean_error_per_question", "Mean error (sub-levels)", 1, "1 sub-level"),
        ("within_one_per_question", "Share within one sub-level", None, None),
    ]
    for ax, (key, title, ref, ref_label) in zip(axes, panels):
        ax.set_facecolor(SURFACE)
        ends = {}
        for level in TRUE_LEVELS:
            y = results[level][key]
            if key == "within_one_per_question":
                y = [v * 100 for v in y]
            ax.plot(x, y, color=SERIES_COLORS[level], linewidth=2, label=f"true level {level}")
            ends[level] = y[-1]
        _label_line_ends(ax, x[-1], ends, min_gap=8 if key == "within_one_per_question" else 0.12)
        if ref is not None:
            ax.axhline(ref, color=TEXT_MUTED, linewidth=1, linestyle="--")
            ax.annotate(ref_label, (0, ref), xytext=(2, 4), textcoords="offset points", color=TEXT_MUTED, fontsize=8)
        if key == "within_one_per_question":
            ax.set_ylim(0, 100)
            ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter())
        else:
            ax.set_ylim(bottom=0)
        ax.set_title(title, color=TEXT_PRIMARY, fontsize=11, loc="left")
        ax.set_xlabel("Questions answered", color=TEXT_MUTED, fontsize=9)
        ax.set_xlim(0, config.MAX_QUESTIONS + 1)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.tick_params(colors=TEXT_MUTED, labelsize=8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(GRID)
    axes[0].legend(frameon=False, fontsize=8, labelcolor=TEXT_PRIMARY)
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def write_summary(results: dict, path, runs: int, seed: int) -> None:
    """Write the metrics as a Markdown table, which is also the chart's table view."""
    lines = [
        "# Simulated learners",
        "",
        f"{runs} simulated tests per true level, seed {seed}. Question difficulty noise "
        f"{DIFFICULTY_NOISE} points; weak area {WEAK_AREA_GAP} points below; "
        f"unavailable: {', '.join(f'{l} {a}' for l, a in sorted(UNAVAILABLE))}.",
        "",
        "| True level | Within one sub-level | Avg questions | Weak area ranked lowest (chance 25%) | Weak area in lowest two (chance 50%) |",
        "|---|---|---|---|---|",
    ]
    for level, r in results.items():
        lines.append(
            f"| {level} | {r['within_one']:.0%} | {r['avg_questions']:.1f} | "
            f"{r['weak_lowest']:.0%} | {r['weak_lowest_two']:.0%} |"
        )
    lines += ["", "Mean error in sub-levels after each question (tests run to 15 questions):", ""]
    lines.append("| Questions | " + " | ".join(TRUE_LEVELS) + " |")
    lines.append("|" + "---|" * (len(TRUE_LEVELS) + 1))
    for i in range(config.MAX_QUESTIONS + 1):
        row = [f"{results[level]['mean_error_per_question'][i]:.2f}" for level in TRUE_LEVELS]
        lines.append(f"| {i} | " + " | ".join(row) + " |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    """Run the simulation and write the summary table and convergence plot."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=1000, help="simulated tests per true level")
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    results = simulate(args.runs, args.seed)
    run_dir = RESULTS_DIR / f"simulation_{datetime.now():%Y-%m-%d_%H%M}"
    run_dir.mkdir(parents=True, exist_ok=True)
    write_summary(results, run_dir / "summary.md", args.runs, args.seed)
    plot(results, run_dir / "convergence.png")

    print("level  within-1  avg-q  weak-lowest  weak-in-2  error@0  error@15")
    for level, r in results.items():
        curve = r["mean_error_per_question"]
        print(f"{level:<6} {r['within_one']:>7.0%}  {r['avg_questions']:>5.1f}  {r['weak_lowest']:>10.0%}  "
              f"{r['weak_lowest_two']:>9.0%}  {curve[0]:>7.2f}  {curve[-1]:>8.2f}")
    print(f"\nResults in {run_dir}")


if __name__ == "__main__":
    main()
