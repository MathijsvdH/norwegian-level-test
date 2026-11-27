# Hvor god er norsken din? 🇳🇴

*How good is your Norwegian?*

A small test that finds your Norwegian (Bokmål) level, from A1 to B2, in about 15 questions. It works a bit like a patient teacher: get a question right and the next one gets harder, get it wrong and it eases off. At the end it tells you where you stand and which grammar trips you up.

I built it for myself, before going on exchange to Trondheim. A normal quiz told me I was "almost B1". I wanted to know *what* was missing.

## What to expect

You get two kinds of questions:

- **Pick the right word.** *Jeg har kjøpt ___ ny sykkel.* Is it **en**, **ei**, **et** or **den**?
- **Fix the sentence.** *I morgen jeg skal reise til Bergen.* Something is off. Can you spot it?

They cover the four things that keep tripping learners up:

| | Example of the problem |
|---|---|
| Word order | ~~I morgen jeg skal~~ → I morgen **skal jeg** |
| Noun gender | ~~et sykkel~~ → **en** sykkel |
| Verb tenses | ~~I går har jeg spist~~ → I går **spiste** jeg |
| Prepositions | ~~interessert for~~ → interessert **i** |

After each answer you see right away whether you got it, and why. At the end you get your level (for example **B1-**), how you did per grammar area, and all your mistakes explained.

Every question is freshly written by an AI that runs on your own computer, so you never get the same test twice. That also means a question can occasionally come out a bit odd. If a sentence makes no sense at all, it's not you, it's the robot. 🤖

## Try it

You need a computer with a reasonably good graphics card. Everything runs on your own machine; nothing is sent to the internet.

1. Install [Ollama](https://ollama.com) and download the AI model:
   ```bash
   ollama pull gemma4:12b
   ```
2. Install [uv](https://docs.astral.sh/uv/), then in this folder:
   ```bash
   uv sync
   ```
3. Start the test:
   ```bash
   uv run python -m streamlit run app.py
   ```
   It opens in your browser. Type your name and go.

Your results are kept on your computer under your name, so the next test starts where you left off and you can see your progress.

*Windows says "An Application Control policy has blocked this file"? See the note in `pyproject.toml`.*

## Good to know

- This is a school project, not an official exam. In tests with simulated learners, the level came out within one step (for example B1- instead of B1) about 85% of the time.
- Each question takes around 10 seconds to make. The next one is prepared while you read the feedback.
- The grammar areas at the end are a hint, not a verdict: each one only gets a few questions. Your list of mistakes tells you more.

Curious how it was built and tested? See [the evaluation report](docs/evaluation_report.md).

Lykke til! 🍀
