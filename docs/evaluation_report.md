# Evaluation report: Adaptive Norwegian Level Test

**Student:** Mathijs · **Date:** November 2026

> **Design challenge:** an adaptive testing app that lets learners of Norwegian (Bokmål), preparing for study in Norway, find out their CEFR level (A1–B2) and which grammar areas hold them back, with **the level estimate within one sub-level of the true level after 15 questions**.

Short version: the level part works pretty well (in simulation), the "what holds you back" part only half works, and I learned a lot about how much LLMs copy whatever you show them. Every experiment with all the details and dates is in [`evaluation_log.md`](evaluation_log.md). This report is the summary.

## 1. What I built

A local AI model (gemma4:12b, running on my own laptop through Ollama) writes every question on the spot. An Elo-style rating, the same idea as in chess rankings, decides which question comes next and when the test can stop. A LangGraph loop glues it all together, SQLite remembers users and answers, and Streamlit is the website you actually click through.

- **Two question types:** multiple choice ("pick *en*, *ei*, *et* or *den*") and, every third question, "fix this sentence".
- **Four grammar areas:** word order (V2), noun gender and agreement, verb tenses, prepositions.
- **Quality control:** every generated question has to survive a bunch of checks in code (spaCy looks at word classes and agreement; no answer hidden in the sentence; a subject; a full sentence; no repeats), plus an AI judge that checks there's exactly one right option.
- **Grading:** multiple choice is just right or wrong, no AI needed. A typed sentence gets compared to the answer key first; if it's different, the AI grades it three times, with spaCy's analysis of what changed. If the three verdicts don't agree, the answer is marked "unsure" and doesn't count.
- **Rating:** 12 steps from A1- to B2+. It takes into account that you can guess right on multiple choice. The test stops after 15 questions, or earlier when your level stops moving.

**What changed compared to my proposal** (each because of something I measured):
- **Fill in the blank became multiple choice.** With an open gap there were often several right answers ("Vi går ___ fjellet": på, til and i all work), so as a learner you couldn't know what was being asked.
- **I dropped the short writing prompts.** The "fix this sentence" questions already give open answers with explained mistakes, and this was supposed to stay a small exercise.
- **Weak grammar areas are shown as a ranking plus your actual mistakes**, not as a hard "this is your weak spot" (see 3.3 for why).

## 2. Which AI model? NorMistral vs. the general ones

My plan was to use NorMistral, a model trained specifically on Norwegian, hoping it would write more natural questions. I let three models write the same 16 questions (4 levels × 4 grammar areas):

| Model | Run 1: examples in the prompt | Run 2: no examples |
|---|---|---|
| NorMistral 7B instruct | 16/16 valid format, ~0 usable | 0/16 valid |
| qwen3.5:9b | 16/16 valid, ~half usable | 10/16 |
| gemma4:12b | 16/16 valid, ~10–11 usable | 15/16 |

NorMistral writes nice Norwegian, but it just didn't get the task. In run 1 it only produced gaps because it copied my example sentence. Without examples it basically never wrote a gap at all, and gave answers in English or Nynorsk, or even template placeholders like `{{name}}`. **So I went with gemma4:12b.**

The other big lesson from run 1: **all models copied my prompt examples way too much.** Almost every mistake traced back to a phrase in the prompt (my jacket example sentence, "Etter jobben", "(liten)"). Telling the model "don't reuse this" didn't help at all; small models follow what you *show* them, not what you *forbid*. Removing the examples and getting variety from a random topic fixed it.

One thing I didn't test, and wish I had: all my prompts were in English, while NorMistral was trained on Norwegian instructions. Its output (good Norwegian, task not understood) looks exactly like a model that doesn't follow English instructions well. Prompting it in Norwegian could change the result a lot. That's the first thing I'd try next.

## 3. Results per evaluation item

### 3.1 Question quality

How gemma's questions improved over five rounds (my first read of 16 questions per run). In runs 4 and 5 I did every run twice, on the same topics as before *and* on new topics, to make sure I wasn't just fixing the exact questions I'd already seen.

| Run | What changed | Good | Bad ones that still got through |
|---|---|---|---|
| 1 | open gap, examples in prompt | ~10–11 | ~5, plus gaps with several right answers |
| 2 | no examples, checks in code | ~8–9 | ~6 |
| 3 | multiple choice | 11 | 3 |
| 4 | word order and verb fixes | 12 / 12 | 2 / 3 |
| 5 | final checks | 11 / 10 | 0 / 2 |

The number of good questions only went up a little. The real win is that way fewer bad questions slip through (from about 5–6 to 0–2 per 16), and every question now has exactly one intended answer. When I ran all 72 questions that had passed before through the final checks, they caught 8, all of them actually bad, and didn't reject a single good one. What's still not great: gemma can't write B1 word order questions at all (the test just skips that combo), and sometimes English sneaks in ("had", "I").

**Hand check (from the proposal: correct Norwegian, one right answer, right level):** the "Good" and "Bad" counts above come from reading every generated question by hand during development, about 110 questions over the five runs. A question only counted as good if it was correct Norwegian with one right answer. I didn't score the three criteria separately, and "right level" was only judged roughly. The tables with empty columns for a more formal check per criterion are in `eval/results/*/question_check.md`.

### 3.2 Simulated learners: does it find the right level?

I made fake learners with a known level (somewhere in A2, B1 or B2) and let each one take the test 1000 times. To make it less of a "the test grading its own homework" situation, I made it harder than the test expects: every question's real difficulty was a bit random, and B1 word order questions weren't available, just like in the real app.

| True level | Within one step of the right level | Questions used on average |
|---|---|---|
| A2 | 87% | 13.8 |
| B1 | 89% | 13.5 |
| B2 | 83% | 14.6 |

![Convergence: average error and share within one step, after each question](../eval/results/simulation_2026-11-27_2316/convergence.png)

My first settings were way off for B2 learners: only 43% got the right level. The test starts at B1-, and once you account for guessing, a right answer on an easier question barely moved the rating up, so strong learners never got high enough in 15 questions. Bigger rating steps fixed that (I tuned them on different random learners than the ones in the final run). As a sanity check, I also calculated the statistically best possible estimate from the same answers: 86% / 89% / 90%. So the simple Elo rating gets almost everything out of the answers that there is to get.

**Against my success criterion:** in simulation, the level lands within one step after at most 15 questions in 83–89% of tests. That's close to the goal, but keep in mind these are simulated learners, not real people.

### 3.3 Weak grammar areas

I gave fake learners one area that was clearly weaker (two steps lower). That area came out as the lowest one in 50–54% of tests (pure guessing would be 25%), and in the bottom two in 68–73% (guessing: 50%). A hard "this is your weak area" rule flagged areas just as often for learners who didn't have a weak area at all. Even a 60-question test only got to about 65–70%.

The reason: **15 multiple-choice answers just don't say enough.** That's about four per area, and you can guess right 25–50% of the time. So the result screen shows the ranking as a hint, next to your actual mistakes with explanations, which tell you a lot more.

### 3.4 Grading: how accurate and how consistent?

I made 30 learner answers to 10 "fix this sentence" questions and labelled them by hand: 13 correct (9 of those different from the answer key, like another valid fix or an allowed spelling variant) and 17 wrong (mostly almost-right answers).

| | Same verdict all 3 times | Accuracy | False alarms (right answer marked wrong) | Misses (wrong answer marked right) |
|---|---|---|---|---|
| All 30 | 29/30 (97%) | 25/29 (86%) | 2/13 (15%) | 2/16 (12%) |
| The 26 the AI had to grade | 25/26 (96%) | 21/25 (84%) | 2/9 (22%) | 2/16 (12%) |

- **False alarms** were correct Bokmål that the grader didn't know was allowed: *den nye hytten* (the masculine form of a feminine noun) and *toget var gått* (*være* as the helper verb). Both times it confidently stated a stricter rule than Bokmål actually has.
- **Misses** were answers that changed the meaning: *Vi bor i nærheten av Oslo* ("near Oslo" instead of "in Oslo") got accepted because it's grammatical. The grader is good at grammar, not at checking whether the meaning stayed the same.
- **Consistency:** one clearly wrong answer got different verdicts across the three runs. It got flagged and wouldn't have counted, which is exactly what the triple check is for.

I didn't tweak the prompt to fix these on purpose: then I'd be tuning it to this exact test set and would need new answers to measure it fairly. Also, with only 30 answers, one mistake more or less moves the percentages by 6–8 points, so read these as rough numbers.

### 3.5 Real check: my own result

I took the full test myself: **B1, rating 764, 9 out of 15 right.** 764 is right in the middle of B1 (700–800), so the test is a bit more positive than the static quiz that told me "close to B1, not quite there". The two are one step apart, which is within what the test is supposed to be accurate to.

The mistakes it showed me were mostly spot on: four times I picked *den* where it had to be *det* or *de* (*det* været, *de* skyer, *det* gamle huset), and I wrote "et **liten** hus" instead of "et **lite** hus". That's a real pattern I recognise: I default to *den* and forget about neuter and plural.

But my own test also showed two problems the evaluations above missed:
- **13 of my 15 questions were about noun gender.** I got only one preposition question, one verb tense question and zero word order questions. The cause: B1 word order is skipped, and when a B1 verb or preposition question fails to generate, the test falls back to another area at the same level instead of the same area at another level, and noun gender questions almost always succeed. So for me the area ranking meant very little. **Fixed after this test:** the fallback now tries the same area at the next level first (so a B1 learner gets A2 word order questions instead of yet another noun gender one). Re-running the simulation with this fix gave practically the same level accuracy and slightly better area detection; those are the numbers in 3.2 and 3.3.
- **One broken question got through:** "I tror at det blir en solig dag i morgen" (English "I", and *solig* isn't a word; it should be *solrik*). I fixed "I" to "Jeg", which was a correct fix, and still got marked wrong. One other question was debatable: it wanted "**om** sommeren" instead of "**på** sommeren", while *på* is also used.

So: the level matches my own feeling and the quiz, the mistakes it explained were useful, but the test needed a better spread over the grammar areas (fixed afterwards).

## 4. Limitations

- The level accuracy comes from simulated learners; real people will be messier.
- Making a question takes about 10–15 seconds. The app hides some of that: the first question loads while you type your name, and the next one while you read the feedback.
- gemma4:12b can't write B1 word order questions, so the test skips them.
- The grader doesn't know every allowed Bokmål variant, and doesn't really check whether the meaning was kept.
- The grammar areas are a hint, not a diagnosis (see 3.3). In my own test 13 of 15 questions were about noun gender because of how the fallback worked; that's fixed now, but not yet tried in a real test (see 3.5).
- A question's difficulty is just the level it was made for; it isn't calibrated on real answers.
- I only prompted NorMistral in English; in Norwegian it might do a lot better (untested, see section 2).

## 5. Conclusion

Putting the LLM inside a loop does what a plain chatbot can't: it keeps track of your level, picks every next question based on how you're doing, and grades open answers in a way that's checked and repeatable. In simulation the level comes out within one step in 83–89% of 15-question tests, which is close to what I aimed for. The "what's holding you back" part only half works: multiple-choice answers say too little per area, and the explained mistakes from the "fix this sentence" questions turned out to be the more useful part.

My three biggest takeaways:
1. LLMs copy your prompt examples instead of following your rules.
2. A Norwegian-specific model is no use if it doesn't get the task (at least when you talk to it in English).
3. Most of the quality gains came from simple checks in code, not from writing better prompts.
