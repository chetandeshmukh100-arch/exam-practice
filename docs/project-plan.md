# Project Plan: NSW Selective Practice App

Status: DRAFT. Builds on `docs/requirements.md` and `docs/functional-spec.md`. No code is written until the plan is approved.

MLP = Minimum Lovable Product: each release is small but usable and pleasant for the child and parents, and each builds on the one before. Order runs from the most basic to the most advanced.

## Summary

| MLP | Name | What the family can do | Output tokens (written) | Total tokens processed |
|---|---|---|---|---|
| 1 | Sit a paper | Sign in with a username and password, sit a hand-loaded paper one question at a time, see a score | 50-70k | 2-3M |
| 2 | Daily AI paper | Generator makes verified papers; daily paper with explanations | 80-100k | 4-6M |
| 3 | Reports and weak areas | Per-question time, reports, coaching, next paper targets weak topics, exam modes | 60-80k | 3-5M |
| 4 | Sample papers | Upload papers, extract, review, approve; 3 of 15 original questions | 130-170k | 8-12M |
| 5 | Advanced | AI auto-approve, ZIP and diagrams, Thinking Skills depth, notifications, hardening | 110-150k | 7-10M |
| | **Total** | | **about 430-570k** | **about 24-36M** |

## How to read the token numbers
- **Output tokens** are what Claude writes: code, tests, docs. Roughly 12 tokens per line of code, plus tests and fixes.
- **Total tokens processed** adds everything Claude reads while working: re-reading files, tool results, the growing conversation. Most of it is cached input, which is billed at a small fraction of the normal price and counts differently against usage limits.
- These are order-of-magnitude estimates, accurate to about plus or minus 50%. Debugging, changed requirements and large file reads move them most. Keeping each MLP in its own session and keeping files small keeps them lower.
- They cover building the app only. Running the generator later costs extra tokens (see the end).

## MLP 1: Sit a paper (most basic)
**Goal:** a child can sign in and sit a timed paper, one question at a time, and see a score.

**Build**
- Repository setup: React frontend, FastAPI backend, `.env` handling, tests. Runs locally on SQLite; Supabase Postgres and Render deployment are optional at this stage.
- **Local accounts, no Google:** the admin creates a username and password for each person; login returns a signed token; passwords are stored hashed; repeated wrong tries lock a username briefly; deactivating a person takes effect at once. Roles: admin and learner.
- Admin adds learners and the second parent, and can reset passwords.
- Import a paper from a JSON file (questions, four options, answer, explanation) so the home script is not needed yet.
- **Upload a scanned paper (PDF, JPG, PNG):** the admin uploads the files and types the answer key; the child sees the pages as images and picks A-D per question. Answers, time per question and scoring work as for any paper. **AI extraction (pulled forward from MLP 4, simple form):** the admin clicks "Extract questions with AI"; a script on the home computer reads the pages with `claude -p`, writes explanations and runs an independent second solve; the admin reviews and approves, and the paper becomes one-question-at-a-time text. Still to come in MLP 4: sample-paper library, pattern profiles, original-file deletion, ZIP uploads, auto-approve.
- Exam screen: one question at a time, timer, question palette, flag, review page, submit with confirmation.
- Answers autosave; server-side deadline; basic score screen.

**Done when:** both parents and a child sign in with their usernames; a loaded 15-question paper can be sat and scored; a learner cannot read another learner's data.

**Tokens:** 50-70k output, 2-3M processed. Heavy part: login security and the exam screen.

## MLP 2: Daily AI paper
**Goal:** papers arrive every day without hand-writing questions.

**Build**
- Exam config files (`generator/exams/*.yaml`) read by the app and the script.
- Home script: prompt templates, `claude -p` generation, JSON validation, four-option check, step-by-step Year 6 explanations, second blind solve, retry and drop rules.
- Similarity check against earlier questions; question history for the 30-day rule.
- Auto-publish when checks pass; failed papers logged; admin inbox and pull-a-paper.
- Daily assignment per learner; admin sets question count and time.
- Summary screen shows each answer and its explanation.

**Done when:** running the script produces a published 15-question paper that passes all checks, and the child sees it the next day.

**Tokens:** 80-100k output, 4-6M processed. Heavy part: prompt design and iterating on question quality.

## MLP 3: Reports and weak areas
**Goal:** the app learns what the child finds hard and shapes the next paper.

**Build**
- Per-question time, answer changes and flags stored.
- Real-exam and Flexible practice modes chosen by the admin at start; pause and resume for Flexible.
- Weakness scoring per topic and the weighted topic mix for the next paper, with admin override before release.
- Admin reports: score trend, accuracy by topic and sub-skill, time per question, mode used.
- Learner summary: pacing view and time-management coaching tips.
- Per-learner settings screen.

**Done when:** after five papers, the report is correct against a hand calculation and the next paper favours weak topics.

**Tokens:** 60-80k output, 3-5M processed. Heavy part: charts and the scoring tests.

## MLP 4: Sample papers
**Goal:** your own papers shape the questions.

**Build**
- Upload panel: drag and drop, file and ZIP rules, blur warning, details form, answer-key options, rights tick box.
- Private storage, quarantine area and signed links.
- Home script extraction: split into questions, tags, diagram crops, proposed answers marked unverified.
- Sample detail screen: original page beside extracted questions, edit, delete, re-run, approve.
- Status flow, samples list and filters, "Waiting for generator" banner.
- Pattern profile updated on approval with version history.
- Daily paper uses 3 original and 12 new questions for topics with approved "My upload" samples.
- Original files deleted after approval; delete-a-sample rules and "source removed".

**Done when:** a PDF upload becomes reviewed questions, approval deletes the file, and a daily paper includes 3 originals as normal questions.

**Tokens:** 130-170k output, 8-12M processed. This is the largest MLP: file handling, extraction prompts, and the review screen.

## MLP 5: Advanced
**Goal:** less admin effort, more variety, ready for daily family use.

**Build**
- AI auto-approve setting with labels and undo.
- ZIP upload checks, nested and unsafe path rejection, storage limit warnings.
- Generated SVG diagrams and the "where appropriate" diagram setting.
- Thinking Skills topics and similarity tuning; "unverified pattern" labelling.
- Online-source pattern building with source links.
- Daily email digest if the free tier allows; admin inbox polish.
- **Google sign-in** replacing local accounts (Supabase auth, allow-listed emails), as in requirement A1.
- Accessibility pass, offline answer sync, error handling, audit log, backups, and a security review.
- Later releases: Reading, then Writing with manual review.

**Done when:** all stories in `docs/requirements.md` pass their acceptance tests, and a security review finds no open issues.

**Tokens:** 110-150k output, 7-10M processed.

## Cross-cutting work in every MLP
- Tests written alongside code (unit, API, and a few end-to-end checks).
- Update `README.md`, `CLAUDE.md` and the specs when behaviour changes.
- Small commits, pushed to `main` after each approval.
- Each MLP ends with a demo against its "done when" line before the next begins.

## Running cost after the build (generator)
Each daily paper of 15 questions uses roughly 40-70k tokens in `claude -p`: generation, explanations, the blind solve, and retries. Extracting a 10-page sample paper uses roughly 30-60k. Batch generation a week at a time keeps this predictable against your plan limits.

## Risks that would raise the numbers
- Poor-quality scans or tricky PDFs make extraction prompts take more iterations.
- Real-exam rules that differ from the assumptions (question counts, back-navigation) cause rework in MLP 1 and 3.
- Render free-tier sleep and Supabase pauses need workarounds.
