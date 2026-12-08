# RedPen

**RedPen marks up a client's project request before work begins, so nobody builds on a guess.**

Paste a request like *"Build a modern website quickly"*. RedPen shows what the client actually confirmed, what is unclear and what is missing, quoting the client's own words for every point. It then drafts an editable brief and a short, prioritised list of questions to send back.

Built by **Team Pixel** (Akshay Singh) for the BriefReady problem statement.

Live: https://redpen-mauve.vercel.app

## What it does

- **Marked-up request**: the original text stays visible. Confirmed phrases are underlined green, unclear ones highlighted amber, contradictions get a red wavy underline.
- **Confirmed / Unclear / Missing**: every Confirmed or Unclear point quotes the exact words it came from. Missing points have no quote, because the client never said them.
- **Quote checker**: AI suggestions are only kept if their quote is found word for word in the request. Anything else is dropped and counted.
- **Contradiction catch**: finds clashes such as “keep it simple” next to “UPI payments”, or “send details later” next to “just start working”.
- **Vague-word decoder**: words like *modern*, *simple*, *ASAP*, *viral* or *like Zara* become concrete questions with example answers.
- **Project-type checklists**: website, app, graphic design, video and writing projects each have a fixed list of decisions, so “Missing” is consistent.
- **Readiness score**: how many key decisions are confirmed.
- **Editable brief**: built from confirmed details only. Everything else says *To be confirmed*. Copy it as Markdown.
- **Client questions**: prioritised, copy-ready as an email or a WhatsApp message.
- **Client-reply loop**: paste the client's answer and settled points move to Confirmed, quoting the reply.
- **Human in charge**: change or remove any label, and edit any brief field.
- **WhatsApp import**: upload an exported chat (.txt), pick who the client is, and only their messages are reviewed.
- **Screenshot reading**: upload a chat or email screenshot; Gemini vision transcribes it and you check the text before review.
- **Client answer link**: send the questions as a link. The client taps answers and sends a link back; opening it fills the brief. No database: the answers travel inside the link.
- **Brief history**: every round (request, reply, client answers, your edits) is saved as a version showing exactly what changed. Recent reviews stay in your browser's drawer.
- **My rules**: add your own checklist items and vague words (e.g. a wedding photographer's "shoot hours" or "cinematic").
- **PDF brief**: download a clean, printable brief to attach to a quote.
- **Hinglish**: understands phrases like *jaldi*, *kal tak*, *budget kam hai* and *simple sa*.
- **Test results page**: live accuracy numbers on a hand-labelled test set, including 8 held-out requests the rules were never tuned on.
- **How it works page**: every step, which one uses AI, and honest limitations.

## How it works

```
paste → privacy mask → project type → checklist + features + vague words + conflicts
                                   ↘ optional Gemini proposals → quote verifier ↗
                                                     → marked-up view, brief, questions
```

| Part | File |
|---|---|
| Web app and API (FastAPI) | `app.py` |
| Page (HTML, CSS, JS) | `static/index.html` |
| Pipeline | `redpen/engine.py` |
| Checklists, vague words, conflicts | `redpen/rules.py` |
| Exact-quote matching | `redpen/textmatch.py` |
| Phone and email masking | `redpen/privacy.py` |
| Optional Gemini extractor (two models, falls back to rules) | `redpen/llm.py` |
| WhatsApp chat parser | `redpen/whatsapp.py` |
| Test set and live scoring | `redpen/testset.json`, `redpen/evaluate.py` |

API: `POST /api/review`, `POST /api/reply`, `POST /api/whatsapp`, `POST /api/screenshot`, `GET /api/results`, `GET /api/health`.

## Run locally

```bash
pip install -r requirements.txt uvicorn
uvicorn app:app --reload
```

Open http://localhost:8000.

Optional AI: set `GEMINI_API_KEY` (free key from Google AI Studio). `GEMINI_MODELS` (comma-separated) defaults to `gemini-flash-latest, gemini-flash-lite-latest`; the second is tried if the first fails. Without a key, RedPen runs on rules only.

## Deploy on Vercel

1. Push this repo to GitHub.
2. On vercel.com, choose **Add New → Project** and import the repo. Vercel detects FastAPI from `requirements.txt` and `app.py`.
3. Optional: under **Settings → Environment Variables**, add `GEMINI_API_KEY`.
4. Click **Deploy**.

## Tests

```bash
pip install pytest
python -m pytest -q
```

The test set includes 12 real project requests shared by four freelancers during our research (names and contact details removed). The tests check that every label quotes the request exactly, that invented AI quotes are dropped, and that replies settle the right fields.

## Accuracy (rules only, computed live at /#results)

| Set | Checks right | Quotes exact | False alarms on clear requests |
|---|---|---|---|
| Held out (20 requests, never used to tune the rules) | 125 / 160 (78%) | 105 / 105 | 0 on 3 |
| Built with (16 requests, incl. 12 from interviews) | 136 / 136 | 96 / 96 | 0 on 2 |

The held-out misses are real: for example “trendy” and “nothing fancy” are not flagged, and “will pay 500” is not read as a budget.

## Privacy and responsible design

- Phone numbers and email addresses are replaced before any AI sees the text.
- Nothing is stored on a server: no database, no accounts. Saved reviews and your rules live only in your own browser.
- The AI can only propose. Code decides, and nothing is labelled without a verified quote.
- Labels use words and icons, not colour alone. Everything works by keyboard.

## Disclosure

- **AI assistance:** parts of this code were written with help from Claude (Anthropic).
- **AI at runtime:** Google Gemini API (optional).
- **Libraries:** FastAPI, Pydantic. Fonts from Google Fonts (Libre Baskerville, Courier Prime, Lato).
- **Data:** sample requests from our own freelancer interviews, used with permission.
