"""Elo-style level estimate: one overall rating plus one per grammar area.

How it works:
- A learner has a rating on a 0–1200 scale, split in 12 sub-levels
  (A1- … B2+, 100 points each; see `config.SUB_LEVELS`).
- A question has a fixed difficulty: the middle of its CEFR level
  (A1 = 150, A2 = 450, B1 = 750, B2 = 1050). Questions are generated fresh
  for every test, so there is no answer history to learn their difficulty
  from; their intended level is the best estimate available.
- Before each answer the expected score is the chance of a right answer:
  the Elo curve, raised by the chance of guessing right among the options.
  After the answer the rating moves by K × (actual − expected): a surprising
  answer moves it a lot, an expected one hardly at all.
- K shrinks with every answer, so the first answers quickly find the right
  region and later answers fine-tune.

Why Elo: it needs no training data, updates after every answer (so the next
question can be chosen at the new level), and each step can be explained.
"""

from dataclasses import asdict, dataclass, field

from src import config
from src.models import GrammarArea, Level


def sub_level_middle(sub_level: str) -> float:
    """The rating in the middle of a sub-level, e.g. 'B1-' → 650, 'B1' → 750."""
    return config.SUB_LEVELS.index(sub_level) * config.POINTS_PER_SUB_LEVEL + config.POINTS_PER_SUB_LEVEL / 2


def level_difficulty(level: Level) -> float:
    """The rating of a question at `level`: the middle of that CEFR level.

    A plain level like 'B1' is also the middle one of its three sub-levels
    (B1-, B1, B1+), so this is the middle of that sub-level: B1 → 750.
    """
    return sub_level_middle(level)


def sub_level(rating: float) -> str:
    """The sub-level a rating falls in, e.g. 680 → 'B1-'. Ratings outside 0–1200 are clamped."""
    index = int(rating // config.POINTS_PER_SUB_LEVEL)
    return config.SUB_LEVELS[max(0, min(len(config.SUB_LEVELS) - 1, index))]


def expected_score(rating: float, difficulty: float, n_options: int) -> float:
    """Chance that a learner with `rating` answers a question of `difficulty` correctly.

    The Elo curve gives the chance of *knowing* the answer. A learner who
    doesn't know it can still guess right with probability 1 / n_options, so
    the chance of a right answer is guess + (1 − guess) × know. Without this,
    a lucky guess on a 2-option word order question would count as strong
    evidence of a high level. An open answer (correct-the-sentence) can't be
    guessed; pass `n_options=0` for it.
    """
    know = 1 / (1 + 10 ** ((difficulty - rating) / config.RATING_SCALE))
    guess = 1 / n_options if n_options else 0.0
    return guess + (1 - guess) * know


def k_factor(n_answers: int) -> float:
    """Step size for the next update, shrinking with the number of answers so far."""
    return max(config.K_MIN, config.K_START / (1 + config.K_DECAY * n_answers))


@dataclass
class Rating:
    """One rating (overall or for a grammar area) and the answers that built it."""

    value: float
    n_answers: int = 0
    n_correct: int = 0

    def update(self, difficulty: float, correct: bool, n_options: int) -> float:
        """Move the rating after one answer; returns the change."""
        change = k_factor(self.n_answers) * (float(correct) - expected_score(self.value, difficulty, n_options))
        self.value += change
        self.n_answers += 1
        self.n_correct += int(correct)
        return change


@dataclass
class LearnerRating:
    """The full estimate during a test: overall, per grammar area, and its history.

    `history` holds the overall rating at the start and after every answer;
    the stop condition and the convergence plots use it. `asked_areas` holds
    the grammar area of every question, in order.
    """

    overall: Rating
    areas: dict[str, Rating]
    history: list[float] = field(default_factory=list)
    asked_areas: list[str] = field(default_factory=list)

    @classmethod
    def start(cls, rating: float | None = None) -> "LearnerRating":
        """A new estimate, starting from an earlier result or from `config.START_SUB_LEVEL`.

        The area ratings start at the same value as the overall rating: with
        no answers yet, there is no reason to think any area is weaker.
        """
        value = rating if rating is not None else sub_level_middle(config.START_SUB_LEVEL)
        return cls(
            overall=Rating(value),
            areas={area: Rating(value) for area in config.GRAMMAR_AREAS},
            history=[value],
        )

    def record(self, level: Level, grammar_area: GrammarArea, correct: bool, n_options: int) -> None:
        """Update the overall and area rating after one answered question."""
        difficulty = level_difficulty(level)
        self.overall.update(difficulty, correct, n_options)
        self.areas[grammar_area].update(difficulty, correct, n_options)
        self.history.append(self.overall.value)
        self.asked_areas.append(grammar_area)

    def to_dict(self) -> dict:
        """Plain data, so the test loop can keep the rating in its graph state."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "LearnerRating":
        """Rebuild a rating from `to_dict` output."""
        return cls(
            overall=Rating(**data["overall"]),
            areas={area: Rating(**r) for area, r in data["areas"].items()},
            history=list(data["history"]),
            asked_areas=list(data["asked_areas"]),
        )

    @property
    def n_answers(self) -> int:
        """How many questions have been answered."""
        return self.overall.n_answers

    def nearest_level(self) -> Level:
        """The CEFR level whose questions are closest to the current rating."""
        return min(config.LEVELS, key=lambda level: abs(level_difficulty(level) - self.overall.value))

    def next_candidates(self) -> list[tuple[Level, GrammarArea]]:
        """(level, grammar area) pairs for the next question, best first.

        - Level: the one nearest to the current rating, so the question is
          neither too easy nor too hard and the answer says the most.
        - Area: first every area once, so each gets a rating; after that the
          weakest area, to find out what holds the learner back. The area of
          the previous question goes last, so the test doesn't keep asking
          about the same area.

        Fallbacks, for when no question can be generated for a pair (B1 word
        order failed in every model comparison run): each area is tried at
        the nearest and the second-nearest level before the next area. An
        earlier version tried all areas at the nearest level first; in a real
        test that turned 13 of 15 questions into noun gender questions,
        because those almost always generate (see docs/evaluation_log.md).
        """
        unasked = [a for a in config.GRAMMAR_AREAS if a not in self.asked_areas]
        if unasked:
            areas = unasked + [a for a in config.GRAMMAR_AREAS if a not in unasked]
        else:
            areas = sorted(config.GRAMMAR_AREAS, key=lambda a: self.areas[a].value)
            previous = self.asked_areas[-1]
            areas = [a for a in areas if a != previous] + [previous]

        levels = sorted(config.LEVELS, key=lambda level: abs(level_difficulty(level) - self.overall.value))
        first = [(level, area) for area in areas for level in levels[:2]]
        rest = [(level, area) for level in levels[2:] for area in areas]
        return first + rest

    def should_stop(self) -> bool:
        """Whether the test can end: enough questions, or the rating has settled."""
        if self.n_answers >= config.MAX_QUESTIONS:
            return True
        if self.n_answers < config.MIN_QUESTIONS:
            return False
        recent = self.history[-(config.STABLE_WINDOW + 1):]
        return max(recent) - min(recent) < config.STABLE_RANGE

    def area_ranking(self) -> list[str]:
        """Grammar areas that were asked, from lowest to highest rating.

        This is a ranking, not a verdict. With about four multiple-choice
        answers per area, the simulation found that a truly weak area comes
        out lowest in only about half of the tests, so the result screen
        presents it as an indication next to the actual mistakes.
        """
        asked = [area for area, rating in self.areas.items() if rating.n_answers > 0]
        return sorted(asked, key=lambda area: self.areas[area].value)

    def summary(self) -> dict:
        """The result as plain data, for the database and the result screen."""
        return {
            "sub_level": sub_level(self.overall.value),
            "rating": round(self.overall.value),
            "n_answers": self.n_answers,
            "n_correct": self.overall.n_correct,
            "area_ranking": self.area_ranking(),
            "areas": {
                area: {"rating": round(r.value), "n_answers": r.n_answers, "n_correct": r.n_correct}
                for area, r in self.areas.items()
            },
        }
