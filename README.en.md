# FF14 Patch Notes Q&A

[![Tests](https://github.com/ysk-rk/ff14-patch-qa/actions/workflows/test.yml/badge.svg)](https://github.com/ysk-rk/ff14-patch-qa/actions/workflows/test.yml)

[日本語](README.md)

A Q&A app (RAG) that answers questions about the FINAL FANTASY XIV: Dawntrail patch notes (7.0–7.57), with sources.

![Screenshot](docs/images/screenshot.png)

### Demo
https://github.com/user-attachments/assets/f3cdd3a4-9259-4b56-bdea-b8b35b8c8b7a



The app and its data are in Japanese.

## The problem

Each patch overwrites parts of earlier patches. For example, one skill's damage falloff for secondary targets went from 65% to 50% in 7.2, to 35% in 7.25, and to 25% in 7.3.

If you simply pass the patch notes to an LLM and ask a question, it sometimes **answers with a value from an intermediate patch**. The main goal of this app is to reduce these "outdated answer" errors.

```text
Q: What is the damage falloff for Machinist's Excavator on secondary targets?

[Current value] 25% (source: Patch 7.3)
[History]
- Patch 7.2: 65% → 50%
- Patch 7.25: 50% → 35%
- Patch 7.3: 35% → 25%
```

## Results

### Dev set (used for tuning)

Measured while adding one improvement at a time (answers generated with gemini-3.5-flash-lite). Along the way, used-up test questions and new "what changed?" questions were added, growing the set from 20 to 54 questions.

| # | Stage | Questions | Retrieval@3 | Correct answers |
| --- | --- | --- | --- | --- |
| 1 | Baseline | 20 | 87% | 19/19 *1 |
| 2 | PvE/PvP filtering | 20 | 93% | 17/19 |
| 3 | Prompt v2 (write out the change history first) | 20 | 93% | 19/19 *1 |
| 4 | Prompt auto (question type and current value decided in code) | 20 | 93% | 20/20 |
| 5 | Hybrid search | 20 | 100% | 19/20 *2 |
| 6 | Expanded to 34 questions (baseline before the fix) | 34 | 96% | 31/34 |
| 7 | History prompt v4 | 34 | 96% | 33/34 *2 |
| 8 | Current-value prompt v5 | 34 | 96% | 34/34 |
| 9 | Expanded to 44 questions (baseline before the fix) | 44 | 97% | 43/44 *2 |
| 10 | Boost sources matching the question's job | 44 | 97% | 44/44 |
| 11 | Expanded to 54 questions (baseline before the fix) | 54 | 96% | 53/54 *3 |
| 12 | Split long chunks for embedding only (final form for the 54 questions) | 54 | 96% | 54/54 |

```mermaid
xychart-beta
    title "Retrieval@3 (bars) and answer accuracy (line) by stage (x-axis: # in the table)"
    x-axis ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"]
    y-axis "%" 80 --> 100
    bar [87, 93, 93, 93, 100, 96, 96, 96, 97, 97, 96, 96]
    line [100, 89, 100, 100, 95, 91, 97, 100, 98, 100, 98, 100]
```

\*1 The one "what changed?" question was not scored at this point. Once it was scored, it turned out that v2 had stopped answering it (see below).

\*2 The one miss (q018; n005 in the 44-question set) was answered "not found" even though the correct source ranked near the top. In both cases, a different job's source for the same attribute was also in the results (see below).

\*3 The one miss (m007) was a retrieval failure: the required source did not make the top 8. The embedding model was not reading the later part of long chunks (see below).

The fourth held-out set has since been moved into the dev set as well, and four questions that name a job but whose answer is in a role adjustment (c001–c004) were added, bringing it to 68 questions. After that, the 11 questions of the fifth held-out set (r001–r011) were moved in once they had been run, making 79. The retrieval-only results are below. Retrieval@8 is the share found in the 8 chunks passed to the LLM. The 79 questions have not been run through the LLM yet.

| Configuration | Questions | Retrieval@3 | Retrieval@8 |
| --- | --- | --- | --- |
| Before improvement 18 | 68 | 93% | 98% |
| After improvement 18 (current) | 68 | 96% | 100% |
| After improvement 18 (current) | 79 | 90% | 95% |

The numbers for 79 questions are lower than for 68 because the 11 added questions include some whose required sources are not found by the search (for the 21 "what changed?" questions alone: 66% / 83%). Improvement 18 is explained in section 12.

- **Retrieval@3**: share of required source patches found in the top 3 search results. For each question, the share of its required patches that were found is computed, and these shares are averaged over the questions (unanswerable questions are not counted)
- **Correct answers**: current-value questions must give the right number; "what changed?" questions must mention every required patch; unanswerable questions must answer "not found"

### Held-out test sets (never used for tuning)

Ten questions were committed before any results were seen, and run after the configuration was fixed.

| Round | Configuration | Model | Correct answers | Retrieval@3 |
| --- | --- | --- | --- | --- |
| 1st (t001–t010) | auto + hybrid | gemini-3.5-flash-lite | 10/10 | 93% |
| 1st (t001–t010) | auto + hybrid | gemini-3.8-flash | 6/7 *4 | 93% |
| 2nd (n001–n010) | v4 + hybrid | gemini-3.5-flash-lite | 10/10 | 100% |
| 2nd (n001–n010) | v4, v5 + hybrid | gemini-3.5-flash-lite | 10/10 | 100% |
| 2nd (n001–n010) | v4, v5 + hybrid | gemini-3.8-flash | not measured *5 | – |
| 3rd (m001–m010) | v4, v5 + hybrid + job boost | gemini-3.5-flash-lite | 9/10 *6 | 92% |
| 4th (p001–p010) | v4, v5 + hybrid + job boost + long-chunk splitting | gemini-3.5-flash-lite | 10/10 *7 | 94% |

\*4 Three questions got no answer because of API rate limits and were not re-run. The one miss was a "what changed?" question: the answer left out intermediate changes that a later patch had overwritten. This led to prompt v4 (see below).

\*5 Four attempts between Nov 3 and Nov 5 got no answers because of free-tier server load (503) and rate limits (429), so this was put on hold.

\*6 All three questions shaped like q018 were correct. The one miss (m007) was a retrieval failure: the required source did not make the top 8 (see below).

\*7 The four questions shaped like m007 (the answer sits in a chunk from a long, split table) were also correct. However, these four would most likely have been correct before the fix as well (see below).

The fifth round ran each question 7 times, so it is listed separately. It compares the system before and after improvement 18 (see section 12) with gemini-3.5-flash-lite.

| Round | Before improvement 18 | After improvement 18 |
| --- | --- | --- |
| 5th (r001–r011, role and shared PvP skills, 11 questions × 7 runs) | 0/77 | 42/77 |

The prompt passed to the LLM changed for 8 questions (r002–r009), and all 42 correct answers came from these 8. The 11 questions were chosen only from the shape improvement 18 targets, so this does not show whether it helps with other kinds of questions.

## How it works

```text
Lodestone patch notes (23 pages)
  → extract text and tables, split into chunks (2,932)
  → embeddings (multilingual-e5-small) + Chroma; chunks over 512 tokens are split for embedding only
  → search: filter by PvE/PvP, combine semantic and keyword matching, only when the question's job is determined,
    boost sources for that job and role/shared sources that contain the skill named in the question
  → add job names to the headings of role/shared sources (only in what is passed to the LLM)
  → choose a prompt from the question's wording: v5 for "current value", v4 for "what changed"
  → answer with an LLM (llm.py; currently Gemini, falling back to a lighter model when busy)
  → recompute the current value in code: take the "after" value of the newest patch in the history
  → check the expansion boundary: if that patch predates the latest expansion, withhold the current value
```

| Role | Tools |
| --- | --- |
| Backend | Python 3.12, FastAPI |
| Search | sentence-transformers (multilingual-e5-small), Chroma, rank-bm25 |
| Answers | Gemini API (free tier). The LLM layer is built so the provider can be swapped |
| Frontend | TypeScript, React, Vite |
| Tests | pytest, GitHub Actions |

## What I focused on

### 1. Checking the data by hand surfaced two bugs

- **Wrong heading hierarchy**: In the Lodestone HTML, the top-level sections (such as "Battle") are `h3` elements with a specific class, not `h2`. Deciding the level by tag name alone attached an unrelated "Other" section to PvE job changes.
- **Heading-only items were dropped**: Items whose heading *is* the change (e.g. "The desynthesis skill cap is raised from 720 to 740") had no body text and were missing from the chunks. Fixing this took the count from 2,195 to 2,932 chunks; **about a quarter of the data had been missing**.

### 2. The dev set includes a "different attribute changed later" trap

A skill's potency may have last changed in 7.2 while its falloff last changed in 7.5. A model that just looks for "the newest patch" will cite a patch that never touched the attribute being asked about. Fifteen of the 79 dev questions have this shape.

Expected answers were verified by checking that each patch's "before" value matches the previous patch's "after" value; a missed change would break the chain.

### 3. Moving what the LLM is bad at into code

With a small model, small wording changes in the prompt fixed one question and broke another.

| Prompt | What happened |
| --- | --- |
| v2 | Better at current values, but started answering "not found" to "what changed?" |
| v3 (let the LLM classify the question) | Fixed "what changed?", but broke two current-value questions |

So the **question type** and the **final step of picking the current value from the history** are now decided in code (prompt "auto"). The LLM only writes out the change history from the sources.

### 4. Unscored questions hide regressions

The "what changed?" question was initially left unscored because it is hard to grade automatically. Meanwhile, v2 had stopped answering it, and I only noticed when trying it in the UI. It is now scored by checking that every required patch number appears in the answer.

### 5. A separate held-out test set

All improvements were chosen while looking at the dev questions, so they may only work for those questions. A separate set of 10 test questions was therefore kept aside, never used for tuning, and run after the configuration was fixed. The test questions were committed before any results were seen.

The first test round surfaced a failure the dev set had not shown. On a "what changed?" question, gemini-3.8-flash left out intermediate changes that a later patch had overwritten. The answer began with "summarizing the latest information", which suggests the model applied the "prefer the newest patch" rule to a history question too.

### 6. Rebuilding the question sets before fixing the problem

Once the test results had been seen, those questions could no longer serve as a held-out check. So, **before changing anything**, I:

1. moved the used-up test questions into the dev set
2. added four dev questions where the same attribute is changed and later overwritten
3. wrote a new set of 10 test questions with the same shapes, and committed it
4. fixed the acceptance criteria in advance (all history questions correct, no new misses elsewhere)

The baseline showed the smaller model failing two history questions as well, with answers starting "here is the latest information". The rule causing this is still needed for current-value questions, so I created **v4, which swaps that one rule for "do not omit changes that were later overwritten; list every change in patch order", and is used only for history questions**. The current-value prompt was not changed at all.

Results went from 31/34 to 33/34, and history questions from 4/6 to 6/6. The new test set scored 10/10. However, the four history questions in the test set might have been answered correctly by the old prompt too; the clear evidence for v4 comes from the two dev questions.

### 7. Debugging without calling the LLM, and fixing in the prompt instead of retrieval

The remaining miss (q018) was "What is the max charges of PvP Paladin's Holy Spirit?". The correct source (7.3, 1 → 2) was the top search result, yet the answer was "not found".

A script that prints the sources and prompt without calling the LLM showed that the 7th source was **a different job's (Gunbreaker) "max charges 2 → 3"**, from a newer patch (7.35). The model was likely torn between "use the newest patch" and "this is a different job", and gave up.

Filtering other jobs out of retrieval pushed out a source another question needed, so it was reverted (see the table below). Instead, I created **v5, which keeps the sources as they are and adds to the current-value prompt: "do not use sources about other jobs or skills, even if they mention the same attribute"**. q018 then answered "2 (source: Patch 7.3)", reaching 34/34.

The second held-out set had no question shaped like q018. So I wrote a script that searches the data for places where a different job has a newer change to the same attribute. After confirming that it finds q018 itself, I used it to put three such questions into the third held-out set.

### 8. Changes I tried and reverted

Changes that did not meet the pre-set criteria were reverted and documented.

| Change | Goal | Why it was reverted |
| --- | --- | --- |
| Split multiple changes in one table cell into separate rows | Stop the second change from being missed | Another question's source dropped out of the top 3 |
| Filter retrieval by the job named in the question | Stop the LLM from being confused by a similar change for another job (q018) | Another question's required history source was pushed out of the top 8 |
| Also boost role and shared sources when a skill name in them matches the question (change 12) | Stop the correct source from being pushed down when the answer is in a role adjustment (see section 12) | Retrieval was fixed, but the LLM's answers did not meet the criteria (3 misses). Later adopted in improvement 18, combined with change 13 (see section 12) |
| Add the job names to role-source headings, only in what is passed to the LLM (change 13) | Stop the LLM from treating a correct source headed "Healer" as another job's source | The LLM's answers did not meet the criteria (1 question still missed). Later adopted in improvement 18, combined with change 12 (see section 12) |

In the first two cases, a change that fixed one question pushed out a source another question needed. Only 8 chunks are passed to the LLM, so removing one lets another one in.

### 9. Separating the LLM layer so other models can be compared

On the free tier, gemini-3.8-flash often returns no answer because of load and rate limits, so the v4 and v5 improvements have not been verified on it. To make it possible to compare a paid model or another provider's model, the LLM calls were moved into `backend/app/llm.py`.

- Each provider is one class, and `LLM_PROVIDER` in `.env` selects which one to use (only Gemini for now)
- The fallback to the next model on busy errors is tested with a fake provider, without calling any LLM
- Adding a provider only means adding one class to llm.py; search, prompts, grading and the UI stay the same

### 10. Ranking other jobs' sources lower instead of removing them

v5 only tells the LLM not to use other jobs' sources; those sources are still passed to it. After expanding to 44 questions, the smaller model gave up on n005 in the same way as q018. Four of its top 8 sources were about other jobs.

As section 8 shows, removing other jobs' sources pushes out sources that other questions need. So instead, **nothing is removed: sources whose heading matches the question's job get a small bonus in the hybrid score**.

- **How the value was chosen:** three candidate values (0.005, 0.01, 1/61) were fixed in advance and tried with retrieval only. Among the values that met the criteria (for example, no required source may leave the top 8), 1/61 removed the most other-job sources.
- **Results:** the ranks of the required sources did not change for any of the 44 questions, while other-job sources in the top 8 dropped **from 87 to 37**. Answers went from 43/44 to 44/44, with no new misses.
- **Job names:** they are not hard-coded but built from the patch note headings. New jobs arrive with expansions and major patches, so they are picked up automatically when their patch notes are ingested (for example, Beastmaster, added in 7.56).
- **Held-out results:** in the third held-out set, all three questions shaped like q018 were correct. It is not possible to tell whether v5 or the job boost made the difference.
- **What it surfaced:** the miss, m007, happened because a long table was split across several chunks, and the chunk holding the required row did not even make the top 30 of the semantic search. The top 8 were identical with and without the job boost, so this change did not cause it. It was fixed in the next change (section 11).

### 11. Making hidden rows visible by splitting long chunks for embedding only

I investigated m007 ("What changed for Viper's Reawaken?") without calling the LLM.

- **Cause:** the embedding model (multilingual-e5-small) truncates everything after 512 tokens. Chunks were split at about 1,500 characters, so 332 of the 2,529 PvE chunks were longer than 512 tokens. The Reawaken row in 7.05-0018 starts at token 695, so it was **invisible to the semantic search** (85th in semantic search, 3rd in keyword search, 14th combined).
- **Fix:** the chunks themselves are unchanged; **only for embedding**, long chunks are split into pieces of at most 512 tokens. Each piece gets the chunk's heading line, and a matching piece is mapped back to its original chunk. Chunk IDs, the keyword search and the sources passed to the LLM are unchanged. A single constant (VECTOR_INDEX) switches back to the old behavior.
- **Results:** 7.05-0018 rose to 7th in semantic search and 5th combined, and m007 now includes the 7.05 change. The 54-question dev set went from 53/54 to 54/54. m007 was the only question whose required-source ranks changed. On the other hand, other-job sources in the top 8 rose slightly, from 46 to 50.
- **Held-out results:** the fourth held-out set scored 10/10. It included four questions shaped like m007, but after moving them into the dev set I found that their required sources were already in the top 8 before the fix, so **they would most likely have been correct before the fix as well**. The only miss that turned into a correct answer is m007 in the dev set.

### 12. Looking for my own weak spots, and checking them

Boosting sources that match the question's job (section 10) could push the correct source down when the answer is in a role adjustment, such as one headed "Healer".

- **How I checked:** I searched the data for this shape. In PvE there was only one row, Esuna (7.1, cast time 1.5s → instant), so I wrote four questions, one for each healer job (c001–c004), and added them to the dev set. c003's required source dropped from 2nd to 9th, out of the top 8.
- **I tried two fixes, and reverted both at the time.** Change 12 fixed retrieval, but the LLM gave up on three questions. The same patch, 7.1, has **another job's (Black Mage's) Despair change, "cast time 3s → instant"**, the same shape as q018. Change 13 relabeled the heading passed to the LLM as "Healer (White Mage / Scholar / Astrologian / Sage)"; two questions became correct, but one still missed.
- **Lesson:** with one run per question, I could not separate the effect from the smaller model's run-to-run variation. Next time I check something on only a few questions, I will decide before running how many times to run each one and how many correct answers count as an effect.
- **I combined the two, ran them many times, and adopted them (improvement 18).** The code for the two reverted changes had been kept, set to False. I compared the system with both set to True against both set to False, running c001–c004 20 times each with gemini-3.5-flash-lite (using improvement 17 in section 14). How many more correct answers would count as an improvement was decided before the run. Correct answers went from 36/80 to 60/80. Most of the difference is c003 (0/20 → 20/20), whose required source moved from outside the top 8 to 2nd. c004 scored 0/20 in both cases.
- **Held-out results:** the 11 held-out questions for this shape (PvP), run 7 times each, went from 0/77 to 42/77. Some questions were not fixed (see "Known limitations").

### 13. Preparing for 8.0 (releasing February 23, 2027)

I studied 7.0, the closest thing in the current data, as a model for the next expansion, 8.0.

- **What I found:** the job skill adjustments for 7.0 are not in the patch notes' text; they are behind a "see here" link to the Job Guide. If 8.0 follows the same structure, the app would **answer the last 7.x value as the current value** even after skills are reworked. No dev-set question had 7.0 as a required source, so the evaluation could not show this.
- **Withholding the current value at an expansion boundary:** for a current-value question about a job skill, if the patch behind the answer predates the latest expansion, the current value is replaced with "not found", with the reason, and the history is kept. The latest expansion is derived from the ingested patch versions.
- **Taking every name from a new-job heading:** a heading like "new jobs 'Viper' 'Pictomancer'" used to yield only the first name. Fixed.
- **How I checked:** with the current data (7.x only), neither change alters any answer. The effect is checked by automated tests on made-up 8.0 data, and the wiring into the real answer path was checked with saved answers, without calling the LLM (when the latest expansion was set to 8, the 40 questions predicted to change were exactly the 40 that changed). The 8.0 ingestion runbook is in section 3.8 of the [design doc](docs/design.md) (Japanese).

### 14. Running each question many times, built step by step with a no-LLM check

Following the lesson in section 12 (a single run per question could not separate a real effect from run-to-run variation), I built a way to run each question several times and count how often it is right. Before that, I built a tool (`--replay`) that checks, without calling the LLM, that changes to the evaluation script leave the grading unchanged (improvement 15).

- **How it works:** a fake that returns previously saved answers is put in place of the LLM, and the real retrieval and answer code runs. If a question has no saved answer, it stops; it never falls through to the real LLM.
- **Why it is separate:** I change only one thing at a time. Running each question several times (improvement 17) was built and checked with this tool.
- **Result:** on 68 questions, the fake was called 68 times and the real LLM 0 times. For all 68 questions, the right/wrong results, the answers, and the retrieval results matched the expectation I had prepared before the run.
- **Results survive a stopped run (improvement 16):** when the API was busy, I stopped runs with Ctrl+C, and that threw away every answer collected so far. Before running each question several times, I made the script write each question's result as soon as it is done, so the results up to the stop are kept.
- **Running each question several times and counting the right answers (improvement 17):** the script goes through all the questions once before starting the next round, so even if a run is stopped partway, every question has about the same number of runs, and the same question is never sent twice in a row. Before a run, I count how many LLM calls it will make and keep it to a number that fits within the free tier's daily limit, even with retries.

## Running locally

### Requirements

- Python 3.12
- Node.js 20+
- A Gemini API key (free at [Google AI Studio](https://aistudio.google.com/app/apikey))

### Backend

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create `backend/.env` with your API key:

```text
GEMINI_API_KEY=(your key)
# Optional (defaults to gemini)
LLM_PROVIDER=gemini
```

Fetch the patch notes and build the search index (the fetcher downloads 23 pages once, 5 seconds apart):

```powershell
python scripts\fetch_lodestone.py
python scripts\extract_chunks.py
python scripts\build_index.py
```

Start the API:

```powershell
python -m uvicorn app.main:app --reload
```

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

### Tests and evaluation

```powershell
cd backend
python -m pytest
python scripts\run_eval.py --prompt auto --search hybrid
python scripts\run_eval.py --search hybrid --search-only
python scripts\run_eval.py --replay ..\eval\results\<result-file>.jsonl
python scripts\run_eval.py --replay ..\eval\results\<result-file>.jsonl --repeat 3
python scripts\show_context.py "PvPのナイトのホーリースピリットの最大チャージ数は？"
python scripts\count_other_jobs.py
```

- `pytest` runs the automated tests (112) for the code that does not depend on the LLM or the data. No model or API key is needed.
- `--search-only` measures retrieval without calling the LLM, so it does not use any API quota.
- `--replay` runs the evaluation without calling the LLM, returning the answers from a saved result file instead. Use it to check that a change to run_eval.py gives the same right/wrong results as before. Results are written to `data/debug/`.
- `--repeat N` runs each question N times and counts how often it is right. It goes through all the questions once before starting the next round. When it calls the LLM, count the calls (questions × N) before the run and keep the number within the free tier.
- While running, `run_eval.py` writes each question to a `.partial` file in `data/debug/`, and moves it to `eval/results/` when the run finishes. If the run stops partway, the results so far remain in the `.partial` file.
- `show_context.py` prints the sources and prompt that would be sent to the LLM, without calling it. Useful for debugging a wrong answer.
- `count_other_jobs.py` counts the other-job sources that appear in the top 8 search results.
- Held-out questions are written to `eval/test_questions.jsonl` and run with `--questions ..\eval\test_questions.jsonl`. They are not used to make tuning decisions. The file does not exist right now: the previous set, r001–r011, has been run and moved into the dev set, and is kept under the name `eval/test_questions_2026-12.jsonl`. A new set will be written before the next improvement starts.

## About the data

- The patch notes are © SQUARE ENIX. This repository does not include their text; it only contains the fetching scripts and links to the original pages.
- Before fetching, I checked the Lodestone guidelines and the FINAL FANTASY XIV Terms of Service. To avoid load on the site, the 23 pages are fetched once, 5 seconds apart, and saved pages are never fetched again.
- Content sent to the Gemini API free tier may be used by Google to improve its services. This app only sends public patch notes and the user's question.

## Known limitations

- (Resolved) When a long table was split across several chunks, the chunk holding the required row could be missed by the semantic search (m007). Fixed by splitting long chunks for embedding only
- For a question that names a job but whose answer is in a role or shared adjustment, the job boost could push the correct source down (c003 dropped from 2nd to 9th). Improvement 18 fixed this for c003 and r002–r009 (their required sources moved up; for r005, only one of them). In PvE, the only row of this shape is Esuna
- For r001, r010 and r011, the required sources still do not make the top 8 after improvement 18 (the cause has not been investigated)
- r003 (required source 3rd, 1/7 correct) and c004 (1st, 0/20 correct) are not answered even though the required source ranks near the top. I think the cause is something other than retrieval, but this has not been checked
- For r005, the sources for two of the three patches needed for the history do not make the top 8
- `eval/questions.jsonl` has mixed line endings (CRLF and LF). This has not caused any problems so far
- The v4 and v5 improvements have not yet been verified with gemini-3.8-flash (free-tier load and rate limits)
- When one table cell contains two changes, the second one is sometimes missed
- The question type is decided by keyword matching, so unexpected phrasings can be misclassified
- Grading only checks that the right numbers or patch numbers appear in the answer; it does not verify that the history itself is correct
- The smaller model can miss different questions on different runs under the same settings
- On the Gemini API free tier, busy servers (503) and rate limits (429) can prevent an answer
- New patch notes are not ingested automatically. 8.0 will be ingested by following the runbook in the design doc
- Values that are not in the patch notes' text cannot be answered. Values found only in the Job Guide, such as the 7.0 job skill adjustments, are not in the data
- The structure of the 8.0 patch notes will not be known until February 2027. If it differs from 7.x, it is unverified whether the ingestion scripts still work and whether new job names are picked up

## Documentation (Japanese)

- [Specification](docs/spec.md)
- [Design](docs/design.md)
- [Development notes](docs/notes.md)