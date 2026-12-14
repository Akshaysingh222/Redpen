# RedPen

**RedPen marks up a client's project request before work begins, so nobody builds on a guess.**

Paste a request like *"Build a modern website quickly"*, import a WhatsApp chat, or add a voice note or screenshot. RedPen shows what the client actually confirmed, what is unclear and what is missing, and quotes the client's own words for every point. It then drafts an editable brief and a short, prioritised list of questions, and gets the final brief approved by the client.

Built by **Team Pixel** (Akshay Singh) for the BriefReady problem statement.

Live: https://redpen-mauve.vercel.app

## Try it in one minute

Fastest: open the live site and tap **▶ Watch it run (2 min)**. It plays the whole journey in 8 steps, with Pause, Next and Stop.

Or by hand:

1. Open the live site and tap a sample request on the right. The last one, *Salon owner (hard case)*, shows what the AI adds.
2. Click a marked phrase to see its note. Change a label, or select any words to mark them yourself.
3. Under **Client reply**, tap **Use a sample reply**, then **Update the brief**. Watch the grade rise.
4. Tap **Ask client to approve**, open the link in another tab, type a name and tap **Approve**. Open the link it gives back: the brief is stamped *Approved*.

## Features

**Getting the request in**
- Paste text (up to 6,000 characters).
- Import an exported WhatsApp chat: `.txt` (Android) or `.zip` (iPhone). Pick whose messages are the client's.
- **PDF or Word brief**: Word (.docx) files are read in code; PDFs are read by Gemini. Either way you check the text first.
- **Voice note or screenshot**: Gemini turns it into text (Hinglish is kept in Latin letters, and unclear words are marked `[unclear]`). You check and fix the text before anything is marked.

**Marking up**
- Confirmed phrases get a green underline, unclear ones an amber highlight, and contradictions a red wavy line. Every Confirmed or Unclear point quotes the exact words it came from.
- There are project-type checklists for website, app, graphic design, video, writing, and **client feedback/approval** (mid-project messages such as "looks good, but needs some changes"). A wrong type can be switched from a dropdown.
- Contradiction catch: "keep it simple" next to "UPI payments", or "agreed budget" next to "additional features".
- **The client changed their mind**: in a long WhatsApp chat, a budget, deadline or page count that is stated twice with different values ("Budget ₹15,000" … "budget is now ₹12,000") is flagged, quoting both. Advances, extras and per-item prices are ignored.
- Vague words such as *modern*, *ASAP*, *like Zara*, *jaldi* and *budget kam hai* become concrete questions with example answers.
- Ranges and conditions ("4-5 pages", "if possible") are marked Unclear, never Confirmed.
- Optional AI suggestions (Gemini) can add points, fill checklist items the rules missed, and **correct the project type**. The type changes only if the AI's quote is really in the message, and your own choice from the dropdown always wins.
  A suggestion is kept only if its quote is found word for word in the message.

**Brief and questions**
- A readiness grade (A+ to F). The editable brief is built from confirmed details only; everything else says *To be confirmed*.
- Questions are prioritised and can be sent as WhatsApp or email text, or as an **answer link** the client taps through.
- The client-reply loop: paste their answer and settled points move to Confirmed.
- Brief history: every round is saved as a version showing what changed. PDF download is included.

**Client sign-off**
- **Ask client to approve** makes a link. The client sees the brief read-only, types their name, and taps **Approve** or **Ask for changes** (with a comment).
- The link they send back stamps the brief "APPROVED by NAME on DATE" (or "CHANGES REQUESTED"), adds a version to the history, and prints on the PDF.
- If the brief is edited after approval, RedPen warns that the approval was for an earlier version.

**Learns from your corrections**
- Remove a vague-word note and RedPen offers to **stop flagging that word** in future reviews.
- Select words in the message to mark them Unclear or Confirmed yourself. RedPen offers to **always flag** those words.
- **Insights**: what your clients leave out most, their vaguest words, and what you correct most. RedPen suggests rules (e.g. "you removed 'modern' 3 times: stop flagging it?") with a preview of how many flags that removes across your past reviews. A one-tap "first reply" message asks the things clients usually forget.
- **My rules**: your own checklist items, vague words, and words you never want flagged, with undo. These are kept in your browser.

**Reliability**
- A refresh reopens the review you were working on.
- Double clicks don't send twice. Errors are explained in plain words with a way to retry, and slow requests time out cleanly.
- If the AI fails, RedPen carries on with rules only. Broken links show a message instead of a blank page.

**Demo and developers**
- **Watch it run**: a guided demo that drives the real app, from client message to approved brief.
- The samples replay a **saved real Gemini run** (its quotes verified by code), so the demo is instant and still works if the AI is slow or over its limit. "Run the AI live" reruns it.
- **API**: every feature is an HTTP endpoint (see below and the How it works page), so other tools and AI assistants can use RedPen.

## How it works

```
text / WhatsApp chat / voice note or screenshot (→ Gemini → you check the text)
   → privacy mask (phones, emails) → project type (or your override)
   → rule checks: checklist, features, vague words, conflicts, your rules
   ↘ optional Gemini suggestions → quote verifier (drops anything not word for word) ↗
   → marked-up message, notes, brief, questions → client answers / reply → client approval
```

| Part | File |
|---|---|
| Web app and API (FastAPI) | `app.py` |
| Page (HTML, CSS, JS in one file) | `static/index.html` |
| Pipeline: type, checks, AI merge, reply loop | `redpen/engine.py` |
| Checklists, vague words, conflicts | `redpen/rules.py` |
| Exact-quote matching | `redpen/textmatch.py` |
| Phone and email masking | `redpen/privacy.py` |
| Gemini: suggestions and voice/screenshot to text | `redpen/llm.py` |
| WhatsApp `.txt` and `.zip` parser | `redpen/whatsapp.py` |
| Test sets and live scoring | `redpen/testset.json`, `redpen/replyset.json`, `redpen/evaluate.py` |

**API**
- `POST /api/review`: `{text, use_ai, custom, project_type}`
- `POST /api/reply`
- `POST /api/whatsapp`: `{text}` or `{zip: base64}`
- `POST /api/transcribe`: `{data: base64, mime}`
- `GET /api/results`
- `POST /api/score`: `{id, use_ai}`
- `GET /api/health`

**No database.** Reviews and rules are kept in the browser's localStorage. Answer and approval links carry their content inside the link (base64 JSON). The approval link includes a short checksum of the brief, so later edits are detected.

## Run locally

Needs Python 3.10 or newer.

```bash
git clone https://github.com/<your-account>/RedPen.git
cd RedPen
pip install -r requirements.txt uvicorn
uvicorn app:app --reload
```

Open http://localhost:8000.

**Optional AI.** Set `GEMINI_API_KEY` (free key from Google AI Studio) before starting:

- macOS/Linux: `export GEMINI_API_KEY=...`
- Windows PowerShell: `$env:GEMINI_API_KEY="..."`

`GEMINI_MODELS` (comma-separated) defaults to `gemini-flash-latest,gemini-flash-lite-latest`; the second model is tried if the first fails. Without a key, RedPen runs on rules only, and voice notes and screenshots are switched off with a message.

## Deploy on Vercel

1. Push this repo to GitHub.
2. On vercel.com, choose **Add New → Project** and import the repo. Vercel detects FastAPI from `requirements.txt` and `app.py`.
3. Optional: under **Settings → Environment Variables**, add `GEMINI_API_KEY`.
4. Click **Deploy**.

## Tests

```bash
pip install pytest
python -m pytest -q                         # 43 unit tests
pip install playwright && playwright install chromium
uvicorn app:app &                           # in another terminal on Windows
python tests/e2e/journeys.py http://localhost:8000   # 27 end-to-end checks
```

- **Unit tests** check:
  - Every label quotes the message exactly, and invented AI quotes are dropped.
  - AI failure falls back to rules, and replies settle the right fields.
  - Phones and emails are masked, and WhatsApp Android, iPhone and `.zip` exports are read correctly.
  - The ignore list and the type override work.
  - The test sets have zero false alarms.
- **End-to-end journeys**, run in a real browser:
  - Empty input, a sample request, refresh restore, type switch.
  - Learn-from-correction, select-to-mark, client reply.
  - The full approval round trip, broken links, iPhone zip import, screenshot and voice note.
  - Double click, My rules undo, the results page, Insights, the full Watch it run demo, and no JavaScript errors.

The voice-note and screenshot journeys use a stand-in for Gemini when run offline; on the live site they use Gemini.

## Accuracy (computed live at /#results)

Every test message is labelled by hand **before** RedPen runs on it; the label commits come before the result commits in the history. Rules-only numbers are recomputed on every server start; AI-on numbers were measured on the live deployment (Gemini `gemini-flash-latest`) and can be rerun with **Run with AI on**.

- **Precision** = share of RedPen's flags (Unclear, clash) that were real problems. Few false alarms.
- **Recall** = share of labelled problems (unclear, missing, vague words, clashes) RedPen caught. Few misses.

| Set | | Checks right | Precision | Recall | False alarms on clear requests | Quotes exact |
|---|---|---|---|---|---|---|
| **Final held-out** (12, labelled after every rule and prompt change) | rules only | 64/82 (78%) | 3/3 | 5/16 (31%) | 0 of 4 | 65/65 |
| | **AI on** | **77/82 (94%)** | 11/14 (79%) | **13/16 (81%)** | 3 on 4 | 88/88 |
| **New requests** (35, labelled before running) | rules only | 190/253 (75%, 95% range 69–80%) | 22/22 (100%) | 41/64 (64%) | 0 of 12 | ✓ |
| | **AI on** | **226/253 (89%)** | 34/43 (79%) | **52/64 (81%)** | 6 on 12 | 252/252 |
| Tester messages (10; used to build the feedback checklist) | rules only | 50/51 | 16/16 | 23/23 | – | 39/39 |
| Used while building (36: 12 interview requests + Round 2 held-out set) | rules only | 284/296 | 54/55 | 110/112 | 0 | 226/226 |
| Client replies (10 replies, 36 decisions) | rules only | 33/36 (92%) | | | | |

**What the AI adds, honestly:** it roughly doubles recall on brand-new wording (31% → 81% on the final set) and gets the project type right 44 of 47 times (rules alone: 35 of 47). The cost is precision: some AI flags are reasonable extra questions the labels did not expect ("Friendly tone", "a lighter one"), counted here as false alarms. Each one is a single click to remove, and Insights offers to stop flagging it. Every AI quote was the client's exact words, and none had to be dropped.

On the earlier version of the AI prompt, the same 35 new requests scored 223/253 (88%) with recall 69%; the prompt was then changed to flag style words, comparisons and clashes, and the final held-out set was written afterwards to measure that change fairly.

**Privacy leak test** (`evaluate.privacy_results`, also on the Results page and in the unit tests): 8 kinds of personal detail (email, mobile, landline, UPI ID, PAN, Aadhaar, card, bank account) are each planted in 3 requests, and every prompt that would go to the AI is searched for them. Result: **0 leaks in 24 prompts**. Its first run found a real leak, a UPI ID at the end of a sentence, which was fixed.

**Hard case**: on the *Salon owner* sample, rules alone find neither the deadline nor the budget and can't tell the project type. With the AI on, the type is corrected to Website (quoting "what Lakme has online"), both deadline and budget are marked Unclear with exact quotes ("before the wedding season rush", "around what a phone costs"), and the booking feature is found.

**PDF brief reading** was tested live: a one-page brief came back word for word in 2.7 seconds.

**Screenshot reading** was tested live on 6 WhatsApp-style chat screenshots made from the new requests (one in Hinglish): 132 of 132 words were read exactly, the client was named correctly in all 6, and each took about 3 seconds.

## Feedback from people who tried it

Two people tried the live site on 14 December, on their own (spelling tidied, words unchanged):

- **Abhisek:** "The site looks pretty user friendly and interesting, also the 2 min demo thing helps a lot knowing and understanding the features of it."
- **Nishat Sharma:** "I tried to find a crack on the site. I tried posting images, I used voice comms and even checked out almost everything. It actually surprised me on how good and user friendly it is. The design and everything pretty good."

Two people is a small sample, and neither reported a problem to fix. Sessions with freelancers on their own client messages are next.

## Roadmap

- **Next:** save reviews to an account so they sync across devices, and approvals arrive automatically without the client sending a link back.
- **Next:** a WhatsApp Business integration, so client messages and voice notes arrive without exporting.
- Shared team rules, so an agency's checklist and vague words apply to everyone.
- Turn an approved brief into a quote and milestone plan.
- Grow the labelled test set with more real requests, and rerun the AI-on comparison on every change.
- More languages beyond English and Hinglish (Tamil, Marathi in Latin letters).

## Privacy and responsible design

- Phone numbers, emails, UPI IDs, PAN, Aadhaar, card and bank details are replaced before any AI sees the text, and a leak test checks it. Voice notes and screenshots are sent to Gemini only when you choose to upload them.
- Nothing is stored on a server: there is no database and no accounts.
- The AI can only propose. Code decides, and nothing is labelled without a verified quote. AI transcripts are always shown to you to check first.
- An approval is a record of who tapped Approve and when. It is not a legal e-signature.
- Labels use words and icons, not colour alone. Everything works by keyboard.

## Disclosure

- **AI assistance:** parts of this code were written with help from Claude (Anthropic).
- **AI at runtime:** Google Gemini API (optional).
- **Libraries:** FastAPI, Pydantic. Fonts from Google Fonts (Fraunces, IBM Plex Sans, IBM Plex Mono). Playwright for end-to-end tests.
- **Data:** sample requests from our own freelancer interviews (used with permission, names and contact details removed), and tester messages collected by Akshay Singh.
