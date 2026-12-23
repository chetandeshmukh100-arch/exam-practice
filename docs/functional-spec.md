# Functional Spec: NSW Selective Exam Practice App

Status: DRAFT, awaiting approval. Traces to `docs/requirements.md` (story IDs in brackets). No code until both documents are approved.

## 1. System overview

Three parts:
1. **Web app** (frontend): learner and admin screens, React, hosted as a Render static site.
2. **Backend**: FastAPI on the Render free plan, with Supabase (Postgres, private Storage, row-level security; Google auth from MLP 5). In MLP 1-4 FastAPI issues its own login tokens for local accounts. FastAPI enforces roles; row-level security stays on as a second layer. Render free instances sleep when idle, so the first request after a quiet period is slow.
3. **Generator** (local Python script on the admin's computer): analyses samples, builds pattern profiles, generates and verifies questions with `claude -p`, and uploads papers.

Data flow: admin uploads samples -> generator extracts question metadata -> admin approves pattern profile -> generator creates and verifies the daily paper -> auto-publishes -> learner sits paper -> answers and times recorded -> reports and weak areas update -> next generation request targets weak areas.

## 2. Roles and permissions

| Action | Learner | Admin |
|---|---|---|
| Sign in (username and password in MLP 1-4; Google later) | yes | yes |
| Take assigned papers | own only | n/a |
| View own results and explanations | own only | all learners |
| Manage learners, admins, settings | no | yes |
| Upload samples, approve profiles | no | yes |
| Pull a published paper | no | yes |

Enforced by Postgres row-level security, not only by the UI.

## 3. Screens

### Learner
1. **Sign in**: username and password (MLP 1 to 4). Google sign-in replaces this in MLP 5.
2. **Home**: today's paper(s) with section, question count, time, status (not started / in progress / done / expired); recent scores.
3. **Start test**: shows mode chosen by admin (Real-exam or Flexible), rules, and a Start button.
4. **Exam**: shows **one question at a time**, full screen, as in the real Selective test. Each screen has the question text, optional diagram, options A-D (count from section config), a visible timer, the question number ("Question 7 of 15"), Previous / Next, Flag for review, and a question palette (answered / flagged / unanswered) to jump to any question. The last screen is a review page listing unanswered and flagged questions, with a Submit button and a confirmation step. Submit is not available on the questions themselves. Real-exam mode: no pause, auto-submit at time-up. Flexible mode: Pause and Resume.
5. **Summary**: score, time used, then per question: my answer, correct answer, step-by-step explanation, time spent vs target, and pacing coaching tips.

### Admin
1. **Dashboard**: learners, today's status, alerts (low-confidence papers, failed generations).
2. **Learners**: add learners and admins with a username and password; deactivate; reset passwords (Google email from MLP 5).
3. **Settings per learner**: exam type, sections, topics, difficulty, question count, time limit, default mode.
4. **Samples**: list, upload panel and sample detail (section 12.3).
5. **Pattern profiles**: per topic view of topic mix, difficulty mix and styles, with version history and restore.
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

### 5.1 Sample ingestion [H1-H16]
Superseded by section 12 (Sample papers feature).

### 5.2 Pattern profile [C3, H11]
- Profile per exam section and topic: topic mix %, difficulty mix %, question style frequencies, typical distractor patterns, source list.
- The profile is updated when a sample is approved (section 12.6); the previous version is kept and can be restored.
- A topic with no pattern at all is generated as "unverified pattern" (5.3 step 4).

### 5.3 Paper composition [C4, G1]
Inputs: learner, section, question count (default 15), weak-area weights, admin overrides.
1. Choose topics: proportional to weakness score plus a baseline share so strong topics still appear (default 70% weak-weighted, 30% spread).
2. For each topic: 3 original questions from approved "My upload" samples (not seen by the learner in the last 30 days, unless revising a mistake), the rest generated.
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
- Sample tables (`samples`, `sample_files`, `sample_questions`, `extraction_runs`): see section 12.9.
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
- **Privacy**: accounts created by an admin only (allow-listed Google accounts from MLP 5); no analytics trackers; samples private; delete learner removes all their data.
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

## 12. Sample papers feature [H1-H16]

Replaces the earlier sample ingestion design. Stack for this feature: React screens, FastAPI on Render, Supabase Postgres and private Storage, and the home generator script. AI runs only on the home computer.

### 12.1 Upload rules
| Rule | Value |
|---|---|
| Types | PDF, JPG, PNG, DOCX, TXT, checked by file content (magic bytes) |
| Per file | 20 MB maximum |
| ZIP | 50 MB and 30 entries maximum, 200 MB total uncompressed |
| Rejected | nested ZIP, unsafe paths (`..`, absolute, drive letter, symlink), other types |
| Names | original name kept for display only; stored under a generated id |
| Blur | JPG/PNG checked in the browser (edge-sharpness score and minimum size); shows a warning, not a block |

Flow: the browser asks FastAPI for a signed upload link to a `quarantine/` area of the private bucket, uploads directly, then tells FastAPI. FastAPI checks type, size and (for ZIPs) the entry list by streaming, then moves accepted files to `samples/` and creates records. Rejected files are deleted from quarantine. This keeps large files off the 512 MB Render instance.

### 12.2 Details form
| Field | Rule |
|---|---|
| Exam, section | required, from exam config |
| Topic | required; list from config or "mixed" |
| Label | optional, up to 80 characters |
| Source type | My upload / Online / Both |
| Source link, access date | required for Online and Both; link must be http/https; date not in the future |
| Answer key | same file / separate file (picker or upload) / typed at review |
| Diagrams in generated papers | yes / no / where appropriate (default) |
| Reminder | text plus a required tick box: "I am allowed to use this material and have removed children's names" |

One form per upload batch; a ZIP is one sample unless the admin chooses "one sample per file".

### 12.3 Screens and flows
**Samples list:** name, section, source, uploader, status, question count, date; filters (status, section, source, uploader); search by label. Banner when the generator has not checked in for more than 24 hours.

**Upload panel:** drop zone -> file list with progress, rejections and blur warnings -> details form -> Save. Result: a sample in status uploaded, then queued.

**Sample detail:**
- Header: label, source details, uploader, status, "Waiting for generator" note when relevant, Original file deleted note when relevant.
- Review area: original page on the left (viewer using signed link, absent after deletion), extracted questions on the right with editable text, options, answer, tags, diagram crop, answer status badge (provided, unverified, confirmed, AI approved).
- Actions: Edit, Delete question, Re-run extraction (before approval only), Approve sample, Undo AI approval, Delete sample.

Flows:
1. Upload -> details -> save -> list shows "Waiting for generator".
2. Generator picks it up -> extracting -> needs review.
3. Admin reviews and edits -> Approve -> pattern profile updates -> originals deleted -> approved.
4. Failed -> admin reads reason -> Re-run or Delete.

### 12.4 Status transitions
| From | To | Trigger |
|---|---|---|
| (none) | uploaded | files accepted and stored |
| uploaded | queued | details saved and acknowledged |
| queued | extracting | generator claims the sample |
| extracting | needs review | extraction written back |
| extracting | failed | extraction error or generator timeout (claim expires after 2 hours) |
| needs review | extracting | admin re-runs extraction |
| needs review | approved | admin approves, or auto-approve clears every question |
| failed | queued | admin re-runs |
| approved | needs review | admin undoes an approval or edits an approved question (file not available; edits manual) |
| any | deleted | admin deletes sample |

Approved triggers the profile update and the original-file deletion (12.8). Re-run is not offered after originals are deleted.

### 12.5 Extraction (home script)
1. The script lists queued samples with its own credential, claims one (status extracting, run recorded), and downloads the files by signed link.
2. Files are scanned by Windows Defender real-time protection on the home computer when downloaded; no extra tool.
3. It runs `claude -p` with no tools and a strict prompt that treats file text as data. Output is JSON validated against a schema.
4. For each question: stem, options, option count, answer (if a key exists), topic, sub-skill, difficulty (1-5), steps, word count, has-diagram, distractor pattern, page reference, diagram crop.
5. With no answer key: AI proposes an answer, answer status "unverified".
6. Diagram crops are uploaded to a separate private bucket (`diagram-crops`), kept after originals are deleted.
7. Results are written back in one call and status becomes needs review.

### 12.6 Review, approval and auto-approve
- Approval is per sample and blocked while any question is unreviewed or unverified-and-unconfirmed.
- On approval: questions become available to generation (My upload only, per 12.7); the pattern profile for that topic is recalculated and a new version stored; uploads outrank online items by weight when the profile is built.
- **AI auto-approve** (global setting, off by default, changes logged): after extraction, the generator runs a second blind solve per question. A question is auto-approved only if the blind solve matches the answer and the schema and similarity checks pass. Auto-approved questions show "AI approved" and have an Undo. A sample is approved only when every question is approved; otherwise it stays in needs review with only the remaining questions to check.

### 12.7 Use in daily papers
- Topic with approved "My upload" questions: 3 of 15 are these original questions, 12 are new. Originals are shown as normal questions and never as the file or its pages.
- "Online" and "Both" samples inform the pattern only; their questions are never selected or copied.
- Topic with no samples: 15 new questions from the online pattern, or "unverified pattern" if none.
- Every question has an answer and a step-by-step Year 6 explanation. Originals lacking an explanation get one generated and blind-checked.
- The 30-day no-repeat rule applies to originals.

### 12.8 File deletion
- Triggered when a sample becomes approved: delete every original file, the ZIP, and any answer-key file from storage; set `original_deleted_at`; log it.
- Not triggered by extraction. Review and re-run work until approval.
- Kept: questions, diagram crops, tags, summary, source details and uploader.
- Retry up to 3 times; on failure, alert the admin inbox.
- Deleting a sample: remove its unused questions (not in any published or completed paper) and its diagram crops; questions in published or completed papers stay with `source_removed = true`; any remaining original files are deleted.

### 12.9 Data model changes
- `samples`: id, label, exam, section, topic, source_type (upload|online|both), source_url, accessed_on, answer_key_mode (same_file|separate_file|typed), diagram_policy (yes|no|appropriate), status, uploader_id, summary, original_deleted_at, approved_by, approved_at, created_at, rights_acknowledged_at.
- `sample_files`: id, sample_id, role (paper|answer_key|zip), display_name, storage_path, mime, bytes, sha256, quality_warning, deleted_at.
- `sample_questions`: id, sample_id, ordinal, page_ref, stem, options (json), option_count, answer, answer_status (provided|unverified|confirmed|ai_approved), review_status (pending|approved|rejected), topic, sub_skill, difficulty, steps, word_count, has_diagram, diagram_crop_path, distractor_pattern, explanation, approved_by, approved_at, auto_approved, undone_at.
- `extraction_runs`: id, sample_id, started_at, finished_at, status, generator_version, error.
- `questions`: add `source_sample_id` (nullable) and `source_removed` (boolean, default false).
- `pattern_profiles`: version history retained; each version lists source sample ids.
- `app_settings`: `ai_auto_approve` (boolean, default false), `updated_by`, `updated_at`.
- `audit_log`: id, actor, action, target, detail, at (upload, approve, auto-approve, undo, delete, file deletion, setting changes).
- Storage buckets: `samples` (private; originals; deleted after approval), `quarantine` (private; auto-cleared after 24 hours), `diagram-crops` (private; kept).

### 12.10 Error cases
| Case | Behaviour |
|---|---|
| Wrong type, too large, bad ZIP | rejected with file name and reason; rest of batch continues, except ZIP-wide failures reject the whole ZIP |
| Upload interrupted | file stays in quarantine and is cleared after 24 hours; admin can retry |
| Same file uploaded twice (same hash) | warn and ask whether to continue |
| Generator offline | status stays queued; banner after 24 hours |
| Generator crashes mid-run | claim expires after 2 hours; status failed with reason; re-run allowed |
| Extraction finds no questions | failed: "no questions found" |
| Partial extraction | needs review, with a warning listing pages with no questions |
| Unverified answers remain | approval blocked and the questions are highlighted |
| Original file deletion fails | retry, then admin alert; approval stands |
| Re-run after approval | not offered; edit questions by hand |
| Storage near full | warning at 80%; uploads blocked at 95% |
| Render instance asleep | upload and list show a loading state; requests retry |
| Link or date missing for Online/Both | form cannot be saved |

### 12.11 Security rules
- Admin-only: every sample endpoint requires an admin role, checked in FastAPI on the verified Supabase token and again by row-level security on every sample table and bucket.
- Learners have no policy on `samples`, `sample_files`, `quarantine`; they can read a diagram crop only through a question in a paper they are assigned.
- Files open only through signed links of 5 minutes or less; buckets have no public access.
- Type is verified from file content; stored names are generated ids; original names are escaped when shown.
- ZIP handling streams entries, enforces the entry, size and uncompressed-size limits, rejects traversal and symlinks, and never extracts to disk on Render.
- DOCX files are treated as untrusted: text is extracted only; macros and embedded objects are ignored.
- The generator has its own credential limited to claiming samples, reading their files and writing results; it cannot read learner data. It lives in `.env`, never in git.
- `claude -p` runs without tools and treats file text as data, to resist instructions hidden in uploaded papers.
- Sample files, extracted questions and crops are never written to the repository; `sample_papers/` stays gitignored.
- Every sample action is written to `audit_log` with the acting parent.
- Children's names: reminder, acknowledgement and AI flagging of suspected names at review; flagged items must be fixed before approval.
