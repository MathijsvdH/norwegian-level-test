# Evaluation report: Adaptive Norwegian Level Test

**Student:** Mathijs · **Date:** November 2026

> **Design challenge:** an adaptive testing app that lets learners of Norwegian (Bokmål), preparing for study in Norway, find out their CEFR level (A1–B2) and which grammar areas hold them back, with **the level estimate within one sub-level of the true level after 15 questions**.

The full, dated record of every experiment is in [`evaluation_log.md`](evaluation_log.md); this report summarises it.

## 1. What was built

A local LLM (gemma4:12b via Ollama) writes every question on the fly; an Elo-style rating decides the next question and when to stop; a LangGraph loop ties it together; SQLite stores users, sessions and answers; Streamlit shows the test and the result.

- **Question types:** multiple-choice gap questions (options are grammatical variants of one word, such as *en / ei / et / den*) and, every third question, correct-the-sentence questions.
- **Grammar areas:** word order (V2), noun gender and agreement, verb tenses, prepositions.
- **Quality control:** each generated question passes checks in code (spaCy word classes and agreement, no answer given away, a subject, a complete sentence, no repeats) and an LLM judge that checks there is exactly one right option.
- **Grading:** multiple choice is right or wrong without an LLM. An open answer is compared with the reference; if it differs, the LLM grades it 3× with spaCy's analysis of what differs. Disagreeing verdicts are flagged and don't count.
- **Rating:** 12 sub-levels (A1- … B2+) of 100 points; the chance of a right answer includes the chance of guessing; the test stops after 15 questions or when the rating settles.

**Changes from the proposal**, each based on an evaluation result:
- Fill-in-the-blank became **multiple choice**: an open gap often had several right answers ("Vi går ___ fjellet": på, til, i), so the learner couldn't know what was asked.
- **Short writing prompts were dropped.** Correct-the-sentence questions already give open answers with explained mistakes, and the exercise was meant to stay small.
- Weak grammar areas are shown as a **ranking with right/wrong counts and the actual mistakes**, not as a verdict (see 3.3).

## 2. Model choice: NorMistral vs. general models

The proposal hoped a Norwegian-specific model (NorMistral 7B instruct) would write more natural questions. Three models generated the same 16 questions (4 levels × 4 areas):

| Model | Run 1: with examples in the prompt | Run 2: without examples |
|---|---|---|
| NorMistral 7B instruct | 16/16 valid, ~0 usable | 0/16 valid |
| qwen3.5:9b | 16/16 valid, ~half usable | 10/16 |
| gemma4:12b | 16/16 valid, ~10–11 usable | 15/16 |

NorMistral writes fluent Norwegian but can't follow the task format: in run 1 it only produced gaps by copying the example sentence from the prompt, and without examples it almost never wrote a gap at all (answers in English, Nynorsk forms, template placeholders). **gemma4:12b was chosen.**

One thing this comparison did not test: all prompts were in English, while NorMistral was instruction-tuned on Norwegian. Its output (fluent Norwegian, but the task not understood) fits a model that follows Norwegian instructions better than English ones. Prompting it in Norwegian might change the result considerably; that is the first experiment I would run next.

A second finding came out of run 1: **the example sentences in the prompt steered all models far too much.** Most errors could be traced back to a phrase in the prompt (the jacket example, "Etter jobben", "(liten)"). Removing all examples and getting variety from a random topic instead fixed the copying.

## 3. Results per evaluation item

### 3.1 Question quality

Gemma's questions over five rounds of improvements (first reading of 16 questions per run; runs 4 and 5 were done on the same topics as before *and* on new topics, to check the gains weren't tuned to one set):

| Run | Change | Good | Bad that passed the checks |
|---|---|---|---|
| 1 | open gap, examples in prompt | ~10–11 | ~5, plus ambiguous gaps |
| 2 | no examples, checks in code | ~8–9 | ~6 |
| 3 | multiple choice | 11 | 3 |
| 4 | word order and verb fixes | 12 / 12 | 2 / 3 |
| 5 | final checks | 11 / 10 | 0 / 2 |

The main gain is that far fewer bad questions get through (from about 5–6 to 0–2 per 16), and every question has one intended answer. Re-running all 72 previously passed questions through the final checks rejected 8, all of them bad, and none of the good ones. Remaining weaknesses: B1 word order questions could not be generated at all (the test skips them), and the model sometimes writes English ("had", "I") or adds needless articles.

**Hand check (proposal: correct Norwegian, one right answer, right level):**
> ✏️ **TO FILL IN** after the hand check of the run 5 tables (`eval/results/2026-11-26_1632_seed2026/question_check.md`, `…_1635_seed7/…`): number of questions checked, and how many had correct Norwegian / one right answer / the right level.

### 3.2 Simulated learners: does the level converge?

Simulated learners with a known true level (uniform within A2, B1 or B2) answered 1000 tests each. To keep this from being circular, each question's real difficulty was off by random noise, and B1 word order was unavailable, as in the real app.

| True level | Within one sub-level | Average questions used |
|---|---|---|
| A2 | 87% | 14.0 |
| B1 | 88% | 13.7 |
| B2 | 84% | 14.7 |

![Convergence: mean error and share within one sub-level per question](../eval/results/simulation_2026-11-26_1706/convergence.png)

The first settings got B2 learners right in only 43% of tests: starting at B1-, correct answers on easier questions barely raised the rating once guessing was counted. Larger rating steps fixed this (tuned on a different random seed than the final run). As a check, the statistically most likely rating from the same answers scores 86% / 89% / 90%, so Elo uses nearly all the information available.

**Against the success criterion:** in simulation the estimate is within one sub-level after (at most) 15 questions in 84–88% of tests. That is close to the target, but measured on simulated, not real, learners.

### 3.3 Weak grammar areas

A simulated learner two sub-levels weaker in one area: that area came out lowest in the ranking in 46–51% of tests (chance: 25%), and among the lowest two in 62–72% (chance: 50%). A "weak area" verdict based on a threshold flagged areas just as often for learners without any weakness. Even 60 questions only reached about 65–70%. **Fifteen multiple-choice answers (about four per area, with a 25–50% chance of guessing) can't reliably show what holds a learner back.** The result screen therefore shows the ranking as an indication, next to the learner's actual mistakes with explanations, which say more.

### 3.4 Grading accuracy and consistency

30 learner answers to 10 correct-the-sentence questions, labelled by hand: 13 correct (9 different from the reference: other valid fixes, rewrites, allowed variant forms) and 17 wrong (mostly near misses).

| | Consistent (3× same verdict) | Accuracy | False alarms (right graded wrong) | Misses (wrong graded right) |
|---|---|---|---|---|
| All 30 | 29/30 (97%) | 25/29 (86%) | 2/13 (15%) | 2/16 (12%) |
| 26 graded by the LLM | 25/26 (96%) | 21/25 (84%) | 2/9 (22%) | 2/16 (12%) |

- **False alarms** were valid Bokmål variants the grader didn't know: *den nye hytten* (masculine form of a feminine noun) and *toget var gått* (*være* as auxiliary). The grader stated stricter rules than Bokmål has.
- **Misses** were meaning changes: *Vi bor i nærheten av Oslo* instead of *i Oslo* was accepted because it is grammatical.
- **Consistency:** one clearly wrong answer got different verdicts across the three runs; it was flagged and would not have counted, as intended.

The prompt was deliberately not tuned on these errors, since a fair re-measurement would then need a new test set. With 30 answers, one error more or less moves the rates by 6–8 points.

### 3.5 Real check: my own result

> ✏️ **TO FILL IN** after taking the test: my result (sub-level and area ranking) compared with the static B1 quiz ("close to B1, not quite"), and whether the mistakes shown matched what I know I struggle with.

## 4. Limitations

- The level accuracy is measured on simulated learners; real learners will be noisier.
- NorMistral was only prompted in English; with Norwegian prompts it might do much better (untested, see section 2).
- Generating a question takes about 10–15 seconds; the app hides part of it behind the feedback screen.
- B1 word order questions can't be generated with gemma4:12b; the test skips that combination.
- The grader misses allowed Bokmål variants and doesn't reliably check whether the meaning was kept.
- Grammar areas are an indication only (see 3.3).
- Question difficulty is the level the question was generated for; it is not calibrated on real answers.

## 5. Conclusion

The LLM inside a loop does what a plain LLM couldn't: it keeps a level estimate, chooses each question based on the answers so far, and grades open answers in a checked, repeatable way. In simulation the estimate lands within one sub-level in 84–88% of 15-question tests, close to the design challenge's target. The second half of the challenge, which areas hold a learner back, is only partly met: multiple-choice answers carry too little information per area, and the explained mistakes from open questions are the more useful part. The biggest lessons were that prompt examples get copied rather than followed, that a language-specific model is no help if it can't follow the task format, and that most quality gains came from checks in code rather than from better prompts.
