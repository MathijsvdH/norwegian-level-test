# Evaluation log

A dated record of what was tried, what came out, and what changed because of it.
The raw results of each run are in `eval/results/<run>/`, and every LLM call is
logged in `logs/llm_calls.jsonl`.

## Run 1: question generation, first prompt (2026-11-10)

**Setup.** `eval/compare_models.py` asked each candidate model for one
fill-in-the-blank question per level × grammar area (4 × 4 = 16 per model).
Results: `eval/results/2026-11-10_1130/`.

The prompt included a full example question (`I går ___ jeg en ny jakke.`,
hint `(kjøpe)`) plus example phrases inside the grammar-area instructions
(`'I dag'`, `'Etter jobben'`, `'til Bergen'`, `(liten)`, `(subject, verb)`).
The model was also sent up to 8 of its own earlier sentences, with the
instruction not to reuse them.

| Model | Valid JSON | Avg attempts | Avg seconds | Usable (first read, not yet hand-checked) |
|---|---|---|---|---|
| NorMistral 7B warm instruct (Q4_K_M) | 16/16 | 1.38 | 3.0 | ~0 |
| qwen3.5:9b | 16/16 | 1.0 | 1.7 | ~8 |
| gemma4:12b | 16/16 | 1.0 | 6.7 (50 s first call) | ~10–11 |

**Finding: the examples in the prompt steered the output far too much.**
Most errors trace back to a specific phrase in the prompt:

| In the prompt | Shows up as |
|---|---|
| `I går ___ jeg en ny jakke.` / `(kjøpe)` | NorMistral's jacket sentences, at every level and in every grammar area |
| `I dag ___ til Oslo.` / `reiser jeg` | NorMistral's Oslo sentences |
| `'til Bergen'` | NorMistral's Bergen sentences |
| `'I dag'` / `'Etter jobben'` | 3 of 4 word-order questions from both qwen and gemma start with "Etter …" |
| `(liten)` | qwen's "en liten brødrister", gemma's hint "(liten)" |
| `'(subject, verb)'` | NorMistral copying the literal placeholder `(subject, verb)` as its hint |

The instruction "do not reuse it" did not help: small models follow what the
prompt *shows* more than what it *forbids*, and naming the example only
repeats it.

**NorMistral looked useless, probably largely because of this.** Almost every
NorMistral question is a copy or a recombination of the prompt's examples, and
it ignored the grammar area (its "noun gender" questions are verb questions).
This run therefore cannot tell whether NorMistral is a weak question writer or
just very sensitive to examples. Run 2 tests this by removing all example
sentences.

**Other problems found.**
- Rules that only the code can enforce were left to the model. "Never put the
  answer elsewhere in the sentence" was broken by qwen's "Etter jobben ___ vi
  hjem." with answer "går vi", which gives "går vi vi hjem".
- Hints gave the answer away: gemma's hint "(en)" for answer "en", "(det)" for
  "det". A validator for this was added after run 1.
- The B2 level description listed modal verbs, which are A1/A2 material.
- Language errors: qwen used the Danish/Swedish spelling "køre" and invented
  forms ("nyen", "brødristere"); gemma wrote "skii" and "har vært" where "er"
  is needed.

**Decision.** gemma4:12b became the default model (most usable questions).
This is revisited after run 2.

## Changes for run 2

- No example sentences in the prompt. Variety comes from a random topic and,
  for word order, a random fronted element chosen in code (seeded, so every
  model gets the same topic for the same question).
- Earlier sentences are no longer sent to the model. Repeats are caught in
  code with a similarity check instead.
- B2 description: past perfect, s-/bli-passive, abstract topics, no modal verbs.
- Checks in code, each counted separately when it rejects a question:
  answer in the sentence, hint gives the answer away, a word repeated after
  filling the gap, missing fronted element, too similar to an earlier
  question, wrong word class for the grammar area (spaCy), and a solvability
  check (the model answers its own question without seeing the answer).
- Word order hint built in code from the answer ("begynte jeg" → "(jeg, begynte)"):
  without an example, gemma copied the hint *instruction* into the hint field.

## Run 2: prompt without examples + checks in code (2026-11-10)

Results: `eval/results/2026-11-10_1416/`. Same 16 level × area cells per model,
topics seeded so every model got the same topic per cell.

| Model | Passed checks | Avg LLM calls | Avg seconds | Most frequent rejections |
|---|---|---|---|---|
| NorMistral 7B warm instruct | 0/16 | 10.9 | 48 (excl. one 832 s question: laptop asleep) | invalid output 62, wrong word class 6, answer in sentence 5 |
| qwen3.5:9b | 10/16 | 4.4 | 14.5 | wrong word class 16, unsolvable 14 |
| gemma4:12b | 15/16 | 3.6 | 18.4 | unsolvable 7, answer in sentence 4, repeated word 4 |

"Passed checks" is not the same as "good": see the first read of the passed
questions below. The hand check is still to be done.

**What improved.**
- No more copying: topics and fronted elements vary (beach, office,
  restaurant, …), and the "Etter …" bias in word order questions is gone.
- The checks mostly reject the right questions. All 11 of qwen's word order
  rejections by the spaCy word-class check were real: qwen keeps putting only
  the verb in the gap and leaving the subject in the sentence ("Hjemme ___ jeg
  hver dag.", answer "er"). Most "unsolvable" rejections were broken or
  ambiguous questions (Danish "boede", "en stor prosjekt", "nervøs ___"
  where om/med both work).
- False rejections found: 2, both word order questions where the solver
  answered only the verb ("spilte" for "spilte jeg").

**What the checks missed (gemma's passed questions, first read).**
- Noun gender is the weakest area: 3 of 4 passed questions have an
  agreement error in the answer: "Jeg kjøpte *en* nye bil", "Jeg bor i *et*
  store hus", "Jeg har kjøpt *en* nye laptopen min" (should be "den").
- The hint ends up inside the sentence in 4 questions
  ("Jeg ___ (å bruke) mobilen min nå.").
- One accepted answer is English: "had" instead of "hadde" (B2 verb tense). The
  solvability check didn't catch it, which shows its known weakness: the
  model agrees with itself.
- One broken sentence: "I ___ (kjøpe) en ny jakke i går …" (answer "kjøpte").
- qwen passed an incomplete sentence: "Etterpå ___," and "en ___ (stor) trær".

On a first read, about 8–9 of gemma's 16 run 2 questions are good, against
about 10–11 in run 1. So **run 2 is not clearly better on quality**: copying is
gone and broken formats are caught, but without an example the models are
less sure of the format (hints inside the sentence), and agreement errors in
noun gender pass every check. The hand check of both runs has to confirm this.

**Cost.** The checks and the solvability call raise gemma's time per
question from 6.7 s to 18.4 s (3.6 LLM calls per question). That is too slow to
generate questions while a learner waits; the app would have to prepare the
next question in advance, or run without the solvability check.

**NorMistral: the examples were not the real cause.** Without an example sentence it writes fluent Norwegian sentences but almost never a `___` gap,
and its answers are often English ("a", "an", "the") or Nynorsk ("ein",
"eit"); it once returned template placeholders (`{{name}}`). In run 1 it only
produced gaps because it copied the example. It doesn't follow this task
format, with or without examples. It also once got stuck repeating tokens
(Ollama aborted with "token repeat limit reached"); that is now retried as
invalid output instead of crashing the run.

## Decision: fill-in-the-blank becomes multiple choice (2026-11-26)

**Problem.** An open gap often has several correct answers, and the learner
can't tell which one is meant. In "Vi går ___ fjellet" på, til and i all work;
in "Jeg kjøpte ___ nye bil" it is unclear whether an article, a possessive
(*min*) or *den* is asked for. Listing all accepted answers only moves the
problem to grading, and the run 2 hints caused their own errors (hints giving
the answer away, hints inside the sentence, the hint instruction copied as a
hint).

**Change.** Questions are multiple choice, and the options are grammatical
variants of one word, so the test measures grammar, not vocabulary:

| Area | Options | Wrong options made by |
|---|---|---|
| Noun gender | en / ei / et / den / det / de (or a possessive family) | code; *en* and *ei* are never each other's wrong option, since both are right for feminine nouns |
| Word order | the answer's words in other orders | code (a two-word answer gives only 2 options) |
| Verb tense | other forms of the same verb | the LLM |
| Preposition | other common prepositions | the LLM |

The hint is gone: the options show what is asked.

**Consequences for the plan.**
- Fill-in-the-blank answers are now right or wrong without an LLM, so grading
  them is instant and fully consistent. The spaCy + LLM grader from the
  proposal moves to "correct the sentence" and the short writing prompts, and
  so does the grading-accuracy evaluation (~30 hand-labelled answers).
- Guessing: 25% chance with 4 options, 50% with 2. The rating has to take the
  number of options into account.

**New checks.** No brackets in the sentence; a complete sentence (at least 4
words, ending with . ! or ?); the answer agrees with its noun in gender,
number and definiteness (spaCy morphology, articles and *den/det/de* only:
the small model doesn't tag possessives as determiners, and it misses "en
nye bil" because it reads "nye" as indefinite there); all options belong to
the grammar area's word class. The solvability check became a judge: the
model gets the finished question and lists every option that gives a correct
sentence; the question passes only if that is exactly the answer. Failures are
counted as `answer_judged_wrong` (wrong answer key) or
`distractor_also_correct` (two right options).

**Environment note.** Smart App Control started blocking the launcher
`python.exe` that uv puts in `.venv`. `.venv` was rebuilt with Python's own
venv launcher, which is allowed (see the comment in `pyproject.toml`).

## Run 3: multiple choice + new checks (2026-11-26)

Results: `eval/results/2026-11-26_1619/` (same seed as run 2). NorMistral was
left out: run 2 showed it can't produce the question format at all.

| Model | Passed checks | Avg LLM calls | Avg seconds | Most frequent rejections |
|---|---|---|---|---|
| qwen3.5:9b | 10/16 | 3.7 | 11.3 | too few options 14, wrong word class 14 |
| gemma4:12b | 16/16 | 3.1 | 8.8 | wrong word class 4, answer in sentence 3, distractor also correct 3, repeated word 3 |

Generation is faster than in run 2 (8.8 s instead of 18.4 s per gemma
question): the code-built options and cheap checks reject bad questions
before the expensive LLM judge runs.

**First read of gemma's 16 passed questions:** 11 clearly good, 2
questionable, 3 bad (run 2: about 8–9 good).
- Questionable: "spare penger ___ fremtiden" with key *for* (*til* is at
  least as natural); "trene på ___ tekniske ferdigheter" with key *de*
  (better with no article at all).
- Bad, and why the checks missed them:
  - "Etterpå ___ følte hun seg mye bedre …", key *sov hun*: the subject *hun*
    also appears later, but the answer-in-sentence check skipped short words.
  - B2 word order: the options were scrambled four-word orders
    ("produsentene de ble lokale"), and the sentence itself was wrong.
  - "… ___ det allerede begynt å regne", key *had*: English again, with no
    correct Norwegian option. The judge accepted it.
- The checks caught real problems: agreement errors ("et" with a definite
  noun) 2×, the judge found a second correct option 3×.

**qwen3.5:9b** still can't write word order questions: it puts only the verb
in the gap ("Om kvelden ___ jeg alltid …", answer *må*), so no options can be
built (14× too few options). Of its 10 passed questions about half are good;
the others contain English ("et stormy vær"), wrong forms ("solen
skinnende") or a wrong tense in the key (*har* where *hadde* is needed).

## Changes for run 4

- Word order: every word of the answer is checked against the rest of the
  sentence, without the short-word exception.
- Word order: the only wrong option is subject before verb, with the subject
  kept as one unit (2 options per question).
- Verb tense: every option needs a verb form according to spaCy (a
  `VerbForm` feature). "had" gets none; "hadde" does. A lone "så" is allowed,
  because spaCy tags the verb "så" as a conjunction.

These fixes target errors seen in run 3, so a rerun on the same topics could
overstate the gain. Run 4 is therefore done twice: on the same topics (seed
2026) and on new topics (seed 7).

## Run 4: word order and verb fixes (2026-11-26)

gemma4:12b only, on the run 3 topics (seed 2026) and on new topics (seed 7).
Results: `eval/results/2026-11-26_1627_seed2026/`, `eval/results/2026-11-26_1629_seed7/`.

| Topics | Passed checks | Avg LLM calls | Avg seconds | Good on first read |
|---|---|---|---|---|
| same as run 3 (seed 2026) | 14/16 | 3.0 | 7.5 | 12 |
| new (seed 7) | 15/16 | 3.0 | 7.2 | 12 |

The gain holds on new topics, so the checks are not just tuned to the run 3
questions. B1 word order failed on both sets (the model keeps putting the
subject in the rest of the sentence).

**Still getting through:**
- *had* as the verb tense answer, in both sets. The new `VerbForm` rule
  caught it in a test sentence, but in these sentences spaCy tags *had* as a
  conjunction (SCONJ), and the exception made for the verb *så* let every
  lone conjunction through. The exception is now limited to the word *så*.
  The B2 description now also says "past perfect (hadde + participle)",
  because the model keeps translating "past perfect" into English "had".
- "I ___ på kino med vennene mine i går." (key *var*): English "I" instead
  of "Jeg". New check: the filled-in sentence must have a subject. Requiring
  it on the main verb flagged a good sentence ("Hjemme er det en stor sofa."),
  so any subject in the sentence counts.
- "Jeg kjøpte ___ røde eple" (key *et*): spaCy tagged *eple* as a proper noun,
  which the agreement check skipped. Proper-noun heads are now checked too.
- Not caught by any check: "Hjemme ___ den enorme skogbrannen herjet …" (key
  *ble skogen*), a broken B2 word order sentence.

**Offline re-check.** All 45 gemma questions that passed in runs 3 and 4 were
run through the updated cheap + spaCy checks. They reject 7, and all 7 are
questions judged bad on the first read; none of the good questions is
rejected. So on this set the new checks have no false alarms.

## Run 5: "hadde" in the prompt, subject check, agreement on proper nouns (2026-11-26)

gemma4:12b only. Results: `eval/results/2026-11-26_1632_seed2026/`,
`eval/results/2026-11-26_1635_seed7/`.

| Topics | Passed checks | Avg LLM calls | Avg seconds | Good / questionable / bad (first read) |
|---|---|---|---|---|
| same as run 3 (seed 2026) | 14/16 | 3.6 | 12.5 | 11 / 3 / 0 |
| new (seed 7) | 13/16 | 3.7 | 13.8 | 10 / 1 / 2 |

- **"hadde" fixed by the prompt:** all three B2 verb tense questions now use
  *hadde*; *had* no longer appears.
- **Bad questions that passed:** "I ___ i Spania forrige sommer." (English
  "I" again: spaCy tagged "I" as a preposition *and* labelled it the subject;
  the subject check now ignores prepositions) and "Neste uke ___ den nye
  nasjonalparken åpne" (key *vil de*, broken B2 word order, not caught).
- **Questionable:** unnecessary articles that are only formally correct ("i
  den skogen", "at de betydelige investeringer"), and "Om vinteren trener jeg
  mye trening".
- **Cost of stricter checks:** fewer cells pass (13–14 instead of 14–15) and
  generation takes longer (12.5–13.8 s instead of 7.5 s), because more
  questions are rejected and rewritten.
- **B1 word order failed in every set of runs 4 and 5.** The model keeps
  repeating the subject in the rest of the sentence, so there is no B1 word
  order question at all; the app will need a fallback for this cell.

**Offline re-check.** All 72 gemma questions that passed in runs 3–5 were run
through the final cheap + spaCy checks: 8 are rejected, all 8 judged bad on
the first read, and no good question is rejected.

## Overview of runs 1–5 (gemma4:12b, first read, not yet hand-checked)

| Run | Format | Passed | Good | Bad that passed | Avg seconds |
|---|---|---|---|---|---|
| 1 | open gap, examples in prompt | 16/16 | ~10–11 | ~5 (plus ambiguous gaps) | 6.7 |
| 2 | open gap, no examples, checks | 15/16 | ~8–9 | ~6 | 18.4 |
| 3 | multiple choice, more checks | 16/16 | 11 | 3 | 8.8 |
| 4 | + word order / verb fixes | 14/16, 15/16 | 12, 12 | 2, 3 | 7.5, 7.2 |
| 5 | + "hadde", subject check | 14/16, 13/16 | 11, 10 | 0, 2 | 12.5, 13.8 |

The number of good questions went up only a little; the main gain is that
far fewer bad questions get through (from about 5–6 per 16 to 0–2), and that
every remaining question has exactly one intended answer. These numbers are
one reader's first impression and must be confirmed by the hand check.

## Rating: simulated learners (2026-11-26)

**Design** (`src/rating.py`). Ratings run from 0 to 1200 in 12 sub-levels of 100
points (A1- … B2+; C1/C2 are left out, these question types can't tell them
apart from B2). A question's difficulty is the middle of its CEFR level (A1
150, A2 450, B1 750, B2 1050). The chance of a right answer is the Elo curve
plus the chance of guessing (1/4, or 1/2 for word order). The test starts at
B1- (650) or the learner's previous rating, asks the level nearest the
current rating, covers each grammar area once and then targets the weakest,
falls back to other levels when a question can't be generated, and stops
after 15 questions or when the rating has moved less than 50 points over the
last 5 answers (after at least 8).

**Simulation** (`eval/simulate_learners.py`). Simulated learners answer with
the model's own probabilities, made harder than the model in two ways: each
question's real difficulty is off by random noise (sd 100 points), and B1
word order is unavailable (as in every model comparison). 1000 tests per true
CEFR level, true rating uniform within the level.

| Settings | A2 within one sub-level | B1 | B2 |
|---|---|---|---|
| first guess: K 150→40, scale 300 (`simulation_2026-11-26_1702`) | 77% | 90% | 43% |
| tuned: K 250→70, scale 200 (`simulation_2026-11-26_1704`) | 87% | 88% | 84% |

The tuned settings came from a sweep (K start, K minimum, decay, scale) on a
different random seed than the final run, so the final numbers aren't tuned
to the same simulated learners. With the first settings B2 learners were
underestimated: the test starts at B1-, a correct answer on an easier
question barely raises the rating once guessing is counted, and 15 questions
weren't enough to climb. On average the test uses 13.7–14.7 questions; the
early stop rarely triggers. Convergence plot and per-question table:
`eval/results/simulation_2026-11-26_1704/`.

**Elo is close to the best possible estimate.** As a reference, the most
likely rating given the same 15 answers (a MAP estimate: maximum likelihood
with a wide prior around the start) scores 86% / 89% / 90% within one
sub-level, against Elo's 86% / 90% / 84%. Only at B2 does the reference do
noticeably better. So Elo, as in the proposal, is kept.

**Finding: 15 multiple-choice questions can't reliably show a weak grammar
area.** A simulated learner 200 points weaker in one area:
- The threshold rule ("area rating ≥ 100 below overall") is useless: the weak
  area is flagged about as often as any area is flagged for a learner without
  one (A2 14% vs 14%, B1 25% vs 48%), and for B2 learners 96% get a false
  weak area, because the area ratings (≈4 answers each) lag behind the
  overall rating as it climbs.
- A MAP estimate per area, pulled towards the overall rating, gives the same
  picture: detection and false alarms rise together.
- Ranking instead of a threshold: the weak area comes out lowest in about
  50% of the tests (chance is 25%), 60% at 30 questions, 65–70% at 60.

The reason is the format: one multiple-choice answer with a 25–50% chance of
guessing says little about one grammar area, and each area only gets about
four questions. This affects the second half of the design challenge ("which
grammar areas hold them back"); a decision on how to report areas is open.

## Decision: grammar areas as a ranking with mistakes (2026-11-26)

The "weak area" label is dropped. The result shows every grammar area with
its right/wrong count, ordered from lowest to highest area rating, next to the
learner's actual mistakes (sentence, chosen option, right option,
explanation). It is presented as an indication, not a verdict. The real
diagnosis of what holds a learner back is left to the later question types
("correct the sentence", short writing), where the grader explains each
mistake; those answers carry far more information than a multiple-choice click.

Simulation with the ranking (`eval/results/simulation_2026-11-26_1706/`, same
seed as the tuned run, so the level results are identical):

| True level | Within one sub-level | Weak area ranked lowest (chance 25%) | Weak area in lowest two (chance 50%) |
|---|---|---|---|
| A2 | 87% | 46% | 62% |
| B1 | 88% | 51% | 71% |
| B2 | 84% | 49% | 72% |

## Found in a real test (2026-11-26)

"Ige var på besøk hos bestefaren sin ___ i går." with options including
*være* and the key *var*: the answer was already in the sentence, so no
option fits. The answer-in-sentence check skipped all answers of three
letters or fewer (meant for articles and prepositions such as *en*, *i*), so
short verbs like *var*, *har*, *er* slipped through; the judge accepted it too.
The exception now only applies to noun gender and preposition questions.

## Correct-the-sentence questions and the grader (2026-11-26)

Every third question is now a correct-the-sentence question: a sentence with
one grammar error, which the learner rewrites. Open answers carry more
information than a multiple-choice click (no guessing, and an explained
mistake per grammar area), which is what the area ranking was missing.

- **Generation:** the model writes the sentence with the error and the
  correction; checks require a real difference of at most 3 words, complete
  sentences, a subject, no repeat, and an LLM judgement that the first
  sentence is wrong and the second right. Asked for a word order error,
  gemma kept writing correct sentences (4 of 4 rejected), so word order
  corrections are built from a checked word order multiple-choice question:
  the gap filled with the wrong option is the error, filled with the answer
  the correction.
- **Grading** (`src/grader.py`): an answer equal to the reference (ignoring
  case and final punctuation) is right without the LLM, an unchanged or empty
  answer wrong. Anything else goes to the LLM with spaCy's word-by-word
  analysis of how it differs from the reference, 3× at temperature 0.5. If
  the verdicts disagree, the answer is flagged and doesn't count toward the
  rating.
- **First grader error found:** "i fjor har jeg bodd" (present perfect with a
  finished past time) was accepted as correct, consistently. A general rule
  in the prompt (finished past time needs the simple past) fixed this case.
  The grading-accuracy evaluation (~30 hand-labelled answers) still has to
  measure how often this kind of thing happens.

## Grading accuracy: 30 hand-labelled answers (2026-11-26)

Test set: `eval/grading_testset.json`, 10 correct-the-sentence questions (all
four grammar areas, A1–B2) with 3 learner answers each: 13 correct (9 of them
different from the reference: other valid fixes, rewrites, allowed variant
forms) and 17 wrong (mostly near misses). Labels drafted by Claude, checked
by hand. Results: `eval/results/grading_2026-11-26_1802/`.

| Answers | Consistent (3× same verdict) | Accuracy | False alarms (right graded wrong) | Misses (wrong graded right) |
|---|---|---|---|---|
| all 30 | 29/30 (97%) | 25/29 (86%) | 2/13 (15%) | 2/16 (12%) |
| 26 graded by the LLM | 25/26 (96%) | 21/25 (84%) | 2/9 (22%) | 2/16 (12%) |

The 4 exact matches are decided without the LLM and are all right.

**The errors follow two patterns:**
- **False alarms are valid Bokmål variants the grader doesn't know.** "den
  nye hytten" (the masculine form of a feminine noun, allowed in Bokmål) was
  rejected as "must be hytta"; "toget var gått" (*være* as auxiliary for a
  verb of motion) was rejected as "must be hadde gått". Both times the
  grader stated a stricter rule than Bokmål has.
- **Misses are meaning changes.** "Vi bor i nærheten av Oslo" (near Oslo
  instead of in Oslo) and "gikk toget allerede" (was leaving instead of had
  left) were accepted because they are grammatical. The grader checks
  grammar much better than whether the meaning was kept.

**Consistency:** one answer got different verdicts across the three runs
("I morgen jeg reiser til Bergen", clearly wrong); it is flagged and would
not have counted toward the rating, which is what the consistency check is
for.

**Not done on purpose:** the prompt could be given rules for these variants
and for meaning changes, but then it would be tuned to this test set and a
new set of answers would be needed to measure it fairly. With 13 correct and
17 wrong answers, one more or fewer error moves the rates by 6–8 percentage
points, so the figures are indications, not precise rates.

## Open question: NorMistral with Norwegian prompts (2026-11-27)

All model comparison prompts were in English. NorMistral 7B warm instruct was
instruction-tuned on Norwegian, and its output (fluent Norwegian sentences,
but no gap, English answers) fits a model that didn't understand English
instructions rather than one that can't write Norwegian. Prompting it in
Norwegian could change the comparison considerably. Not tested for lack of
time; it is the first experiment to run next.

## Real check: my own test (2026-11-27)

Result: B1, rating 764, 9/15 right (static quiz said "close to B1, not quite").
- Questions per area: noun gender 13, preposition 1, verb tense 1, word order 0.
  Cause: `next_candidates` lists pairs level-first, so with B1 word order
  unavailable and B1 verb/preposition generation sometimes failing, the
  fallback (3 pairs) lands on another area at B1, usually noun gender, which
  almost always generates. Fix (not done): try the same area at another level
  before switching areas.
- Mistakes: 4 real *den* vs *det/de* errors and "et liten hus" (should be
  "lite"); one debatable key (*om* vs *på sommeren*); one broken correction
  question ("I tror at det blir en solig dag i morgen": English "I", *solig* is
  not a word). The subject check accepted it because of *det* in the
  subordinate clause, and the learner's correct fix ("Jeg tror …") was graded
  wrong.

Fix (2026-11-27): `next_candidates` now tries each area at the nearest and
second-nearest level before moving to the next area. A new test now starts
with A2 word order instead of B1 noun gender. Simulation rerun
(`eval/results/simulation_2026-11-27_2316/`): within one sub-level A2 87%,
B1 89%, B2 83% (was 87/88/84); weak area ranked lowest 52/54/50% (was
46/51/49), in the lowest two 68/73/72% (was 62/71/72). Not yet tried in a real test.
