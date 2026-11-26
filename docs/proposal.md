# NLP Exercise Proposal: Adaptive Norwegian Level Test

**Student:** Mathijs · **Date:** November 2026

## Design challenge

> Design an **adaptive testing app** to enable **learners of Norwegian (Bokmål)**, **when preparing for study in Norway**, to **find out their CEFR level (A1–B2) and which grammar areas hold them back**, with **the level estimate within one sub-level of the true level after 15 questions**.

**Motivation:** I'm going on exchange to NTNU (Trondheim) in 2027. A static B1 quiz told me I'm close but not quite there. I want to know *where* I stand and *what* is holding me back.

## Why a plain LLM isn't enough

An LLM can write a quiz, but it can't run a test. It doesn't keep a consistent estimate of your level, it doesn't choose the next question based on your answers, and it doesn't reliably grade open answers in the same way every time. This app puts the LLM inside a loop that does all three.

## How it works

```mermaid
flowchart TD
    DB[(SQLite<br/>users, sessions, answers,<br/>verdicts, ratings)]
    DB -->|previous rating or default B1-| S[Start test]
    S --> G[LLM generates a question<br/>at the estimated level, targeting a grammar area]
    G --> UI[Streamlit UI]
    UI --> A[Learner answers]
    A --> GR[Grader<br/>spaCy analysis + LLM, JSON verdict]
    GR --> R[Update rating<br/>overall + per grammar area]
    R -->|save answer, verdict, rating| DB
    R --> D{Estimate stable<br/>or 15 questions?}
    D -->|no| G
    D -->|yes| O[Result: CEFR level + weak areas<br/>with explained mistakes]
    O -->|save result| DB
```

**Question types:** fill in the blank, correct the sentence, and a short writing prompt (2–3 sentences).

**Grammar areas tracked:** word order (V2/inversion), noun gender and agreement, verb tenses, prepositions.

| Component | Choice | Why |
|---|---|---|
| Question generation | Local LLM via Ollama; NorMistral (University of Oslo, Norwegian-specific) if an instruction-tuned version runs well, otherwise a general model | Norwegian-specific training should give more natural questions; the model choice is tested in validation |
| Grading | spaCy `nb_core_news_sm` + LLM returning JSON: correct/incorrect, error area, explanation | spaCy gives the grammatical structure; JSON makes every verdict checkable and logged |
| Level estimate | Elo-style rating: questions and learner have a rating, and each answer moves the learner's rating | Simple, adaptive, easy to explain, no training data needed |
| Question choice | Pick the next question near the current rating, in the weakest grammar area | Converges faster and finds the weak spots |
| Orchestration | LangGraph | The test is a loop with state and a stop condition, not a linear chain |
| UI | Streamlit | Test interface plus a result dashboard instead of a chat window |
| Storage | SQLite: test sessions, answers, verdicts and ratings per user (simple name field, no accounts) | Lets a learner retake the test and see progress over time; logged verdicts also feed the evaluation |
| Deployment | Runs locally, shown in a demo video | Ollama needs a local GPU; hosting would mean a cloud LLM API and an external database, which adds work without adding NLP |

## Validation

- **Simulated learners:** fixed answer sets written at known levels (A2, B1, B2, partly by hand and partly by prompting a model to answer at that level). Check whether the estimate ends up at the right level and how many questions that takes.
- **Grading accuracy:** ~30 hand-labelled answers. Measure how often the grader agrees with my labels, especially false alarms on correct answers.
- **Question quality:** a sample of generated questions, checked by hand: is it correct Norwegian, is there one right answer, does it match the intended level?
- **Consistency:** grade each answer 3×; inconsistent verdicts are flagged and don't count toward the rating.
- **Real check:** compare my own result with the earlier static B1 quiz.

## Deliverables

- This proposal
- Documented code on GitHub
- Short evaluation report with the results above
- Short demo video
