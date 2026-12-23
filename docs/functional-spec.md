# Functional Spec: NSW Selective Exam Practice App

Status: DRAFT, awaiting approval. Traces to `docs/requirements.md` (story IDs in brackets). No code until both documents are approved.

## 1. System overview

Three parts:
1. **Web app** (frontend): learner and admin screens, hosted on Cloudflare Pages.
2. **Backend**: Supabase (Postgres, Google auth, storage, row-level security, Edge Functions).
3. **Generator** (local Python script on the admin's computer): analyses samples, builds pattern profiles, generates and verifies questions with `claude -p`, and uploads papers.

Data flow: admin uploads samples -> generator extracts question metadata -> admin approves pattern profile -> generator creates and verifies the daily paper -> auto-publishes -> learner sits paper -> answers and times recorded -> reports and weak areas update -> next generation request targets weak areas.

## 2. Roles and permissions

| Action | Learner | Admin |
|---|---|---|
| Sign in with Google (allow-listed) | yes | yes |
| Take assigned papers | own only | n/a |
| View own results and explanations | own only | all learners |
| Manage learners, admins, settings | no | yes |
| Upload samples, approve profiles | no | yes |
| Pull a published paper | no | yes |

Enforced by Postgres row-level security, not only by the UI.

## 3. Screens

### Learner
1. **Sign in**: Google button; non-allow-listed accounts see "Ask a parent to add you".
2. **Home**: today's paper(s) with section, question count, time, status (not started / in progress / done / expired); recent scores.
3. **Start test**: shows mode chosen by admin (Real-exam or Flexible), rules, and a Start button.
4. **Exam**: shows **one question at a time**, full screen, as in the real Selective test. Each screen has the question text, optional diagram, options A-D (count from section config), a visible timer, the question number ("Question 7 of 15"), Previous / Next, Flag for review, and a question palette (answered / flagged / unanswered) to jump to any question. The last screen is a review page listing unanswered and flagged questions, with a Submit button and a confirmation step. Submit is not available on the questions themselves. Real-exam mode: no pause, auto-submit at time-up. Flexible mode: Pause and Resume.
5. **Summary**: score, time used, then per question: my answer, correct answer, step-by-step explanation, time spent vs target, and pacing coaching tips.

### Admin
1. **Dashboard**: learners, today's status, alerts (low-confidence papers, failed generations).
2. **Learners**: add/deactivate learners and admins (Google email).
3. **Settings per learner**: exam type, sections, topics, difficulty, question count, time limit, default mode.
4. **Samples**: upload, list, source link for online items, status of extraction.
5. **Pattern profiles**: per topic view of topic mix, difficulty mix, styles; Approve / Request changes.
6. **Papers**: list of generated papers with status, flags, verification results; Pull / Restore; override topics and difficulty before release.
7. **Reports**: per learner (see section 7).
8. **Inbox**: notifications of published papers and failures.

## 4. Exam configuration (YAML)

`generator/exams/<exam>.yaml` defines an exam type; the app reads the same values from the database after sync.

```yaml
exam: selective
display_name: NSW Selective High School Placement Test
sections:
  - id: maths
    name: Mathematical Reasoning
    release: 1
    default_questions: 35      # real length, to verify
    default_minutes: 40        # to verify
    options: 4
    marking: auto
    topics: [number, fractions, algebra, geometry, measurement, data, probability, problem-solving]
  - id: thinking
    name: Thinking Skills
    release: 1
    default_questions: 40
    default_minutes: 40
    options: 4
    marking: auto
    topics: [critical-reasoning, patterns, spatial, logic, data-interpretation]
  - id: reading
    release: 2
  - id: writing
    release: 3
    marking: manual
```

Topic lists above are starting placeholders; the admin edits them. The daily paper length defaults to 15 questions with time scaled proportionally, overridable per learner.

## 5. Functional behaviour

### 5.1 Sample ingestion [C1, C2]
- Admin uploads PDF or images to private storage; files are never committed to git.
- Local script extracts each question and stores: topic, sub-skill, question type, difficulty (1-5), step count, word count, has_diagram, distractor pattern, source (upload or URL + access date).
- Uploaded sources take priority over online sources when building profiles.
- Extraction results are editable by the admin.

### 5.2 Pattern profile [C3]
- Profile per exam section and topic: topic mix %, difficulty mix %, question style frequencies, typical distractor patterns, source list.
- Status: draft -> approved. Re-draft after new uploads; the old approved version stays active until the new one is approved.
- Generation is blocked for a topic with no approved profile, except the "unverified pattern" case (5.4).

### 5.3 Paper composition [C4, G1]
Inputs: learner, section, question count (default 15), weak-area weights, admin overrides.
1. Choose topics: proportional to weakness score plus a baseline share so strong topics still appear (default 70% weak-weighted, 30% spread).
2. For each topic: up to 3 original uploaded questions (not seen by the learner in the last 30 days, unless revising a mistake), the rest generated.
3. If a topic has no uploaded samples, generate all from the online pattern.
4. If no pattern exists, generate from the section config and mark the paper `unverified_pattern`.
5. Shuffle order with an easy-to-hard gradient; shuffle option positions.

### 5.4 Generation and verification [D1-D3]
For each new question the script:
1. Calls `claude -p` with the prompt template and pattern profile; output is JSON (stem, options, correct, explanation, topic, difficulty, diagram spec).
2. Validates schema: option count equals section config, exactly one correct, explanation in plain Year 6 language, no empty fields.
3. **Similarity check**: reject if normalised text similarity above 0.6 to any sample or past question, or same number-masked template, or judged a reword by a second check.
4. **Blind solve**: separate call sees stem and options only; answer must match. Mismatch -> regenerate up to 2 times, then drop and log.
5. Diagrams are produced as SVG from a structured spec and stored with the question.
Paper publishes automatically only if it has all requested questions and every check passed. Otherwise status is `failed` and the admin is notified.

### 5.5 Publishing [D3]
- Script uploads using an admin API key kept in `.env` (never committed).
- Paper status: `draft -> published -> pulled`. Admin can pull any paper; a pulled paper is hidden from learners and in-progress attempts are kept but flagged.
- Admin inbox entry and a daily digest are created on publish.

### 5.6 Taking a paper [E1, E2, B2]
- Questions are served one at a time. The client holds only the current and adjacent questions, and correct answers and explanations are never sent to the learner until the attempt is submitted.
- Time per question is the sum of time the question is on screen; leaving to the palette or review page stops its clock.
- Answers can be changed until submission (Real-exam mode follows the same navigation rule as the real test; confirm during verification).
- Attempt created on Start with mode and time limit copied from settings.
- Server time is authoritative: start time and deadline stored; the client timer is only a display.
- Answers autosaved on each change to local storage and the server; offline answers sync on reconnection.
- Per question record: selected option, correct flag, total time spent (sum of visits), first-view time, number of answer changes, flagged.
- Real-exam mode: auto-submit at deadline. Flexible mode: pause stops the clock; paper expires if not finished by end of the next day.
- A paper not started within 2 days of its date expires and is not stacked.

### 5.7 Marking
Automatic for multiple-choice. Unanswered counts as incorrect with no penalty (matches the real test's no-negative-marking assumption; to verify).

### 5.8 Weak-area scoring [G1]
Per learner and topic, using the last 10 completed papers weighted toward recent ones:
`weakness = 0.6 * (1 - accuracy) + 0.4 * slow_share`, where `slow_share` is the share of questions taking more than 1.5x the target time per question.
Topics with fewer than 3 answers use a neutral weight until data builds up. The admin can see and override the weights.

### 5.9 Coaching [F2]
Rules-based, using recorded times:
- Too slow: questions over 1.5x target time listed with a tip on when to skip and flag.
- Too fast and wrong: questions answered in under 30% of target and incorrect, with a "re-check" prompt.
- Pacing summary: time used per quarter of the paper versus the target line.
Explanations come from the generator's step-by-step solution.

## 6. Data model (summary)

- `profiles` (id, google_email, role, active)
- `learner_settings` (learner_id, exam, section, question_count, minutes, default_mode, topics, difficulty)
- `samples` (id, file, source_type, source_url, accessed_on, status)
- `sample_questions` (id, sample_id, topic, sub_skill, type, difficulty, steps, words, has_diagram, distractor_pattern)
- `pattern_profiles` (id, section, topic, content, status, version)
- `questions` (id, stem, options, correct, explanation, topic, difficulty, diagram_svg, origin: sample|generated, checks)
- `papers` (id, section, learner_id, date, status, unverified_pattern, notes)
- `paper_questions` (paper_id, question_id, position)
- `attempts` (id, paper_id, learner_id, mode, started_at, deadline, submitted_at, status)
- `attempt_answers` (attempt_id, question_id, selected, correct, seconds, changes, flagged)
- `topic_stats` (learner_id, topic, accuracy, slow_share, weakness)
- `notifications` (id, admin_id, type, body, read)
- `question_history` (learner_id, question_id, seen_on) for the 30-day rule

All tables use row-level security: learners read only their own rows; admins read all.

## 7. Reports [F1]
Per learner, filterable by date, section, mode:
- Score trend across papers.
- Accuracy by topic and sub-skill, with weakness ranking.
- Time per question versus target; slowest topics.
- Mode used per attempt (real-exam versus flexible).
- Next paper preview: topic mix with weights and override controls.

## 8. Non-functional
- **Cost**: free tiers only. Supabase pause avoided by daily use.
- **Privacy**: allow-listed Google accounts only; no analytics trackers; samples private; delete learner removes all their data.
- **Resilience**: offline-tolerant answers; server-side deadlines.
- **Accessibility**: readable fonts, high contrast, keyboard navigation; diagrams have text descriptions.
- **Browsers**: current Chrome, Safari, Edge, Firefox; tablet and laptop primary.

## 9. Error and edge cases
- Network lost mid-exam: continue locally; sync later; deadline still enforced from server start time.
- Browser closed mid-exam: Real-exam attempt continues counting down; Flexible attempt is paused on next load.
- Generation failure: no paper published; admin inbox alert; previous unfinished paper stays available.
- Pulled paper while learner is mid-attempt: attempt kept and flagged; excluded from weak-area stats.
- Duplicate submission: ignored after the first.

## 10. Release plan
- **Release 1**: Selective Mathematical Reasoning and Thinking Skills, all stories A-G.
- **Release 2**: Reading section.
- **Release 3**: Writing with manual review.

## 11. Items still to verify (not blocking approval)
- Real question counts, timings, option counts and negative-marking rules for each section.
- Terms of use of each online source before analysing it.
- Whether the daily digest email can be sent within free-tier limits.
