# Riail

Ask a question about GDPR, DORA or the EU AI Act in plain English and see the exact article that answers it. *Riail* is Irish for "rule".

[![Demo: typing a data breach question and seeing GDPR Article 33(1)](docs/demo.gif)](docs/demo.mp4)

[Watch the full 48-second demo](docs/demo.mp4)

**The problem:** companies in Ireland must follow long EU rules on data, IT risk and AI. Finding the right paragraph takes time, and a chatbot can invent one.
**What Riail does:** it finds the paragraph, highlights the key sentence, names the Irish regulator where that matters, and says so when it has no answer.

## Run it

You need Python 3.11 or newer.

```
git clone https://github.com/Abishekmoorthy/riail.git
cd riail
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Mac or Linux
pip install -r requirements.txt
uvicorn riail.app:app
```

Open http://localhost:8000. The API documentation is at http://localhost:8000/docs.

With Docker: `docker build -t riail .` then `docker run -p 8000:8000 riail`.

Run the tests with `pip install -r requirements-dev.txt` and `pytest`.

## How it works

1. `scripts/build_corpus.py` splits the three regulations into 1,690 passages. Each is one paragraph, point or definition, so every result has a precise reference.
2. `riail/search.py` ranks passages with BM25 keyword search. It adds synonyms (a user says "supplier", DORA says "third-party provider").
3. If too little of the question is found in the best passage, the app says there is no clear match.
4. `data/notes.json` adds Irish context and warnings about later changes to the law.
5. `riail/app.py` serves the page and API, limits request rates, and logs each question with the articles shown.

### Why not just ask a chatbot?

A made-up legal answer is worse than none. By default Riail uses no AI model and shows only the legal text and hand-written notes. If you set `ANTHROPIC_API_KEY`, it adds a short AI summary, which is discarded unless every sentence cites a retrieved passage. That check proves a citation is present, not that the sentence is correct. The summary has been tested with a fake reply, not yet with the live service.

## Project layout

| Path | What it holds |
|---|---|
| `riail/` | Search, API, optional AI summary, web page |
| `data/` | The legal passages and the Irish and amendment notes |
| `eval/` | Question sets and the accuracy script |
| `tests/` | 20 automated tests, also run by GitHub Actions |
| `scripts/` | Rebuilds the passages from the source copies |

## Accuracy

Run `python eval/run.py`. The `dev` questions were used for tuning.

| Question set | Right article first | Right article in top 3 | Answered | Off-topic refused |
|---|---|---|---|---|
| Test, first run | 17 of 24 | 22 of 24 | 21 of 24 | 8 of 8 |
| Test, now | 18 of 24 | 23 of 24 | 22 of 24 | 8 of 8 |
| Dev, now | 14 of 20 | 20 of 20 | 20 of 20 | 6 of 6 |

The first run is the fairest figure. It exposed a bug with "Which companies does DORA apply to?", which was then fixed. The question sets are small and were written by the same author as the search, so expect lower scores from real users.

## Settings

| Variable | Purpose |
|---|---|
| `RIAIL_LOG` | Path of the SQLite question log. Set it to empty to turn logging off. |
| `ANTHROPIC_API_KEY` | Turns on AI summaries. Questions are then sent to Anthropic. |
| `RIAIL_MODEL` | Model used for summaries. |

## Limits

- This is not legal advice.
- The AI Act text is the original 2024 version. Regulation (EU) 2026/1744 amended it in July 2026. The app says so, but does not include the amended wording.
- GDPR and DORA text has not been compared with the latest consolidated versions. Recitals are not included.
- The rate limit is kept in memory. Behind a proxy or on several servers, it needs shared storage and the real client address.
- The question log may contain personal data if users type it. Set a retention period before real use.

## Where the legal text comes from

The text is © European Union, https://eur-lex.europa.eu, reused under Commission Decision 2011/833/EU. It was taken from three public copies rather than EUR-Lex directly: [gdpr-mcp-server](https://github.com/6022-labs/gdpr-mcp-server), [dora-knowledge-vault](https://github.com/Powerworks-Global/dora-knowledge-vault) and [eu-ai-act-corpus](https://github.com/saidbazyar/eu-ai-act-corpus). Only the authentic Official Journal version has legal effect. See `NOTICE`.

## Next steps

- Load the consolidated AI Act text and show old and new wording side by side.
- Add meaning-based (embedding) search and compare it on the same questions.
- Add NIS2 and the Irish Data Protection Act 2018.

## Credits

Built by Abishek Eswaramoorthy with help from Claude, an AI assistant.
