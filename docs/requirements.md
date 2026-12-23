# Requirements: NSW Selective Exam Practice App

Status: DRAFT, awaiting approval. No code is written until these requirements and the functional spec are approved.

## 1. Scope

- **Primary target:** NSW Selective High School Placement Test. The app follows the real test format.
- **Release 1 sections:** Mathematical Reasoning and Thinking Skills (both multiple choice, auto-marked).
- **Later:** Reading, then Writing (typed response, needs manual review).
- **Configurable:** exam type and sections are defined in `generator/exams/*.yaml`. OC is kept as another exam type.
- **Hosting:** free tools and free tiers only (see `docs/spec.md`).

## 2. Users and roles

| Role | Count | Sign-in |
|---|---|---|
| Admin (parent) | 2 | Google sign-in |
| Learner (child) | Siblings (several) | Google sign-in |

Each learner has a separate history, reports and weak-area profile.

## 3. User stories and acceptance criteria

### Epic A: Accounts and access
**A1. As an admin, I can sign in with Google and add or remove learners and a second admin.**
- Only allow-listed Google accounts can sign in; anyone else is refused.
- A learner can see only their own data. Admins can see all learners.
- Admin can deactivate a learner without deleting their history.

### Epic B: Exam configuration
**B1. As an admin, I can choose the exam type, sections, topics and difficulty.**
- Exam types and sections come from config files, not hard-coded.
- Admin can set per-paper question count and time limit (default: 15 questions).
- Settings can differ per learner.

**B2. As an admin, I choose the exam mode when starting a test.**
- Two modes: *Real-exam style* (overall section timer, navigate and flag questions, auto-submit at time-up, no pause) and *Flexible practice* (pause and resume allowed).
- The mode is recorded with the attempt and shown in reports.

### Epic C: Sample papers and pattern profile
**C1. As an admin, I can upload sample papers.**
- Uploaded papers take priority over online sources.
- Sample papers are stored privately and never shown to learners as-is, except as the "original questions" in C4.
- Sample paper files are excluded from git.

**C2. As the system, I extract structured data from each sample question.**
- Per question: topic, sub-skill, question type, difficulty, number of steps, wording length, has-diagram, and how wrong options are built.
- Official or free online practice papers are a second source; each records its source link.

**C3. As an admin, I approve a pattern profile per topic.**
- Profile shows topic mix, difficulty mix and question styles.
- It is shown to the admin for approval, and again after new uploads.
- A paper is not generated from an unapproved profile.

**C4. As the system, I build a 15-question daily paper from the profile.**
- 3 original questions from the admin's uploaded papers on that topic, and 12 new questions following the pattern profile.
- If a topic has no uploaded sample, use the online pattern and make all 15 new.
- If neither exists, tell the admin and mark the paper "unverified pattern".

### Epic D: Generation (local script using `claude -p`)
**D1. As an admin, I run a script on my computer that generates papers.**
- New questions use a different context and different numbers from any sample, not a reworded copy.
- Questions too close to a sample are rejected (threshold to be defined; see open question 3).
- Online samples are used for pattern only; their questions are never copied into the app.
- A sample question is not repeated for the same learner within 30 days, except to revise a previously missed question.

**D2. Every question is complete and verified.**
- Four options (A-D, configurable per section), exactly one correct answer.
- A step-by-step explanation in plain Year 6 language.
- A second, blind solve must reach the same answer; otherwise the question is rejected or regenerated.
- Diagrams are included where needed.

**D3. Papers are published automatically when checks pass.**
- Checks: answer verification, similarity, format validity.
- The admin is notified of newly published papers and can pull any paper.
- Failed questions are logged for the admin.

### Epic E: Taking a daily paper
**E1. As a learner, I see today's paper and can start it.**
- One daily paper per learner per section by default. Admin can assign extra papers.
- Questions are shown one at a time, like the real Selective test, with a question number, a palette to jump between questions, flagging, and a final review page before submitting.
- Timer is visible and follows the chosen mode.
- Progress is saved locally and to the server, so a brief connection drop loses nothing.

**E2. As the system, I record each answer and the time on each question.**
- Stored per question: selected option, correct or not, time spent, flagged, number of changes.
- Auto-submit at time-up in real-exam mode.

### Epic F: Reports and coaching
**F1. As an admin, I can see reports for every learner.**
- Score, accuracy by topic and sub-skill, time per question, trends over time, mode used.
- Compare against pace targets (time per question).

**F2. As a learner, I see my own summary after each paper.**
- Each question: my answer, the correct answer, and a simple step-by-step explanation.
- Time-management coaching: where I was too slow or rushed, and a pacing tip.

### Epic G: Adaptive next paper
**G1. As the system, the next paper targets weak areas.**
- Weak areas are derived from accuracy and time per topic.
- The topic mix weights weak topics more heavily.
- Admin can override topics and difficulty before the paper is released.

## 4. Non-functional requirements
- **Cost:** free tools and hosting only.
- **Privacy:** data concerns minors. No public sign-up, no third-party analytics, minimal data kept, access limited to the family.
- **Devices:** works in a modern browser on laptop or tablet; phone usable.
- **Resilience:** answers and timing survive a brief network drop.
- **Maintainability:** exam types and sections configurable via YAML.

## 5. Out of scope (Release 1)
- Reading and Writing sections.
- Public sign-up, payments, other families.
- Paper-based printing workflow.

## 6. Decisions (defaults chosen for earlier open questions)
Change any of these and the specs will follow.

1. **Option count:** four (A-D), configurable per section in the exam YAML (`options: 4`). To verify against real papers before launch.
2. **Real format details:** question counts and timings are config values, not hard-coded. Defaults: Mathematical Reasoning 35 questions / 40 min, Thinking Skills 40 questions / 40 min (assumptions to verify against current NSW Department of Education information). The daily paper is 15 questions with a proportional time (admin-configurable).
3. **Similarity rule:** a new question is rejected if its normalised text similarity to any sample or earlier question is above 0.6, or if it has the same structure with only numbers changed (same template after replacing numbers and names with placeholders), or if a second AI check judges it a reword.
4. **Second blind solve:** a separate `claude -p` call that sees only the question and options, not the intended answer. On mismatch, regenerate that question up to 2 times; then drop it and log it. If the paper cannot reach 15 questions, it is not published.
5. **Missed days:** a missed paper expires after 2 days and is not stacked. Weak-area targeting uses completed papers only.
6. **Notifications:** an in-app admin inbox plus a daily digest email sent from a free Supabase/Resend-tier path if available; otherwise in-app only.
7. **Online sources:** official NSW Department of Education practice material first, then other free public tests. Source URL and access date are stored per file. Used for pattern only. Terms of use are checked per source before use.
8. **Retention:** learner data is kept until an admin deletes the learner; deleting removes all of that learner's attempts and reports. Uploaded sample papers stay private.
