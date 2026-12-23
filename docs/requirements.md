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
**Release note:** MLP 1 to 4 use local accounts, where an admin creates a username and password for each person (story A2). Google sign-in (A1) is delivered in MLP 5 and replaces them.

**A2. As an admin, I can create accounts with a username and password for learners and the other admin.**
- Usernames are 3-32 letters, numbers, dots, dashes or underscores, unique, and not case-sensitive.
- Passwords are at least 6 characters, stored only as salted hashes, and never shown back.
- An admin can reset a password and deactivate an account; a deactivated person is signed out at their next request.
- Five wrong passwords for a username block further tries for 10 minutes; a wrong username and a wrong password give the same message.
- A learner can see only their own data; the last active admin cannot be deactivated.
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

### Epic C: Pattern profile and paper composition
(Sample upload, extraction, review and approval moved to Epic H; former C1 and C2 are superseded by H1-H12.)

**C3. As an admin, I can see the pattern profile per topic, which updates when I approve samples.**
- Approving a sample (H11) updates the pattern profile; no separate profile approval step.
- Profile shows topic mix, difficulty mix and question styles, with the sample list it came from.
- Admin can view and revert to the previous profile version.

**C4. As the system, I build a 15-question daily paper from the profile.**
- For a topic with approved "My upload" samples: 3 original questions from them and 12 new questions following the pattern profile.
- "Online" and "Both" samples guide the pattern only and are never copied into papers.
- If a topic has no samples, use the online pattern and make all 15 new.
- If no pattern exists, tell the admin and mark the paper "unverified pattern".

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

### Epic H: Add sample papers
See section 7 for the full stories and acceptance criteria.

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

## 7. Epic H: Add sample papers (stories and acceptance criteria)

Both parents are admins and can do everything below. Learners can do none of it.

**H0. Scanned paper, pages as-is (delivered early, in MLP 1).** As an admin, I can upload PDF, JPG or PNG files as a paper and type its answer key, and the learner sits it by viewing the pages.
- Files are checked by content, not name; limits are 20 MB per file, 50 MB and 30 files per upload, 60 pages in total; ZIP files are not accepted yet.
- Every file is decoded and re-saved as a plain image, so the original upload is never stored or served.
- The answer key must have one letter A-D per question; a mismatch or a bad file rejects the whole upload and saves nothing.
- Pages are visible only to admins and to an assigned learner who has started the paper.
- Exception to one-question-at-a-time: pages show together, with the answer controls beside them. Time per question is attributed to the question currently selected.

**H0b. Extract a scanned paper into text questions (delivered early).** As an admin, I can have the AI read a scanned paper and turn it into one-question-at-a-time text.
- The admin requests extraction; the paper shows "Waiting for the generator" until the home script runs.
- The script returns each question with options, an AI answer, a second independent answer (not for diagram questions), a Year 6 step-by-step explanation, topic and difficulty.
- The admin sees the AI answer next to their typed key, with a warning where they differ, and edits anything before approving. The admin's key is used unless changed.
- Nothing reaches a child until the admin approves; approval is refused if the paper is being sat at that moment.
- Questions that need a diagram show the chosen page image; no other page is visible to the child after approval.
- The script uses a separate secret key, treats page content as data, and deletes downloaded pages when finished.

**H1. Upload files.** As an admin, I can drag and drop one or many files, or pick them, to upload.
- Accepted types: PDF, JPG, PNG, DOCX, TXT. Type is checked from file content, not the extension.
- Maximum 20 MB per file. A file over 20 MB is rejected with the file name and reason; other files in the batch still upload.
- Any other type is rejected with a reason.
- Each file shows progress and ends as uploaded or rejected.

**H2. Upload a ZIP.** As an admin, I can upload a ZIP containing papers.
- Maximum 50 MB and 30 files per ZIP. Over either limit, the whole ZIP is rejected.
- A ZIP inside a ZIP is rejected. An entry with an unsafe path (absolute path, `..`, drive letter, symlink) rejects the whole ZIP.
- Entries of unaccepted types or over 20 MB are skipped and listed; the rest are accepted.
- Total uncompressed size above 200 MB rejects the ZIP (zip-bomb guard).

**H3. Blurry photo warning.** As an admin, I am warned when a JPG or PNG looks blurry or low resolution.
- A warning shows beside that file before saving. I can continue anyway or remove the file.
- The warning is stored on the file and shown again at review.

**H4. Details form.** As an admin, I describe each upload before it is saved.
- Required: exam, section, topic (the value "mixed" is allowed), source type (My upload, Online, Both).
- Optional: label.
- Online and Both require a link (valid http/https URL) and an access date; the form cannot be saved without them.
- Any question paper or topic set is allowed; it need not follow the Selective format.
- A reminder is shown: upload only material we are allowed to use, and remove children's names.
- The reminder must be acknowledged with a tick box before saving.

**H5. Answer key.** As an admin, I say where the answers are.
- Options: in the same file; a linked separate file; typed at review.
- "Separate file" requires choosing or uploading that file, which is stored and deleted like the paper.
- Whichever I choose, the sample can be saved.

**H6. Diagram setting.** As an admin, I choose whether generated papers use diagrams for this sample's topic.
- Options: yes, no, where appropriate (Selective style). Default: where appropriate.
- The generator follows the setting for new questions on that topic.

**H7. Private storage.** As an admin, I know uploaded files are private.
- Files are stored in a private Supabase bucket. No public URL exists.
- A learner account cannot list, download or open any sample file (verified by test).
- Admins open files only through short-lived signed links.

**H8. Waiting for generator.** As an admin, I see that extraction needs my home computer.
- After saving, status is uploaded, then queued, and the sample shows "Waiting for generator".
- Nothing is lost if the computer is off for days.
- The list shows when the generator last checked in.

**H9. Extraction.** As the system, my home script extracts questions.
- It splits the file into questions and tags topic, sub-skill, difficulty, steps, wording length, has-diagram and how wrong options are built.
- Diagrams are kept as cropped images linked to their question.
- Results are written back and status becomes needs review. If it cannot extract, status becomes failed with a reason, and I can re-run.
- File content is treated as data only; instructions inside a file are never followed.

**H10. Answers when there is no key.** As an admin, I am told when answers are guesses.
- With no answer key, the AI proposes an answer for each question, marked "unverified".
- An unverified answer must be confirmed or changed by me before approval, unless auto-approve passes it (H12).

**H11. Review and approve.** As an admin, I review extracted questions beside the original page.
- I can edit question text, options, answer and tags; delete a question; re-run extraction.
- Approval is per sample. It is blocked while any question is unverified or unreviewed, except ones I delete.
- Approving updates the pattern profile; approved "My upload" items outrank "Online" items when both exist for a topic.
- Approval records who approved and when.

**H12. AI auto-approve (optional).** As an admin, I can turn on AI auto-approve.
- It is off by default and is a setting I switch on and off.
- When on, it approves only questions where a second blind solve matches the answer and no check fails. All other questions wait for me.
- Auto-approved questions are labelled "AI approved" and I can undo each one, which returns it to needs review.
- Auto-approve never approves a question whose answer is unverified and unconfirmed by the blind-solve match.

**H13. Use in daily papers.** As the system, I use approved samples as set out in Epic C and D.
- For a topic with approved "My upload" questions: 3 of 15 are original questions, shown as normal questions, never as the file.
- "Online" and "Both" items guide patterns only and are never copied into a paper.
- Topics without samples get 15 new questions.
- Every question, original or new, has an answer and a step-by-step explanation in plain Year 6 language. Original questions without one get an AI-written explanation, checked by the blind solve.

**H14. Original file deletion.** As an admin, I want the original files deleted after approval.
- The original file, any ZIP and any answer-key file are deleted automatically when the sample is approved, not when it is extracted.
- Before approval, review and re-run still work.
- Kept after deletion: questions, diagram crops, tags, summary, source details and uploader.
- Deletion is logged, and the sample shows "Original file deleted".
- If deletion fails, it retries and the admin sees an alert.

**H15. Delete a sample.** As an admin, I can delete a sample.
- Its unused questions are removed.
- Questions already in published or completed papers stay and are marked "source removed".
- A confirmation says how many questions will go and how many stay.

**H16. Samples list.** As an admin, I see all samples.
- Columns: name, section, source, uploader, status, question count, date.
- Status values: uploaded, queued, extracting, needs review, approved, failed.
- Filter by status, section, source type, uploader.

## 8. Sample papers: conflicts with the approved documents, and open questions

### Conflicts and how I resolved them (change any you disagree with)
1. **Stack:** the earlier docs proposed Cloudflare Pages with Supabase Edge Functions. Now FastAPI on Render replaces the Edge Functions; Supabase stays for Postgres, Google auth and private Storage. The repository documents did not mention Neon, so nothing needed replacing there.
2. **Pattern profile approval:** earlier C3 said the admin approves each profile. You now say approval of samples updates the profile, so I removed the separate profile approval and added version history with restore.
3. **Original questions:** earlier text said "uploaded samples" supply the 3 originals. Now only "My upload" samples do; "Both" is treated as pattern-only because you said it is never copied.
4. **File deletion vs re-run:** you want files deleted after approval, but also allow undoing auto-approvals and re-running extraction. After deletion, re-run is impossible. Resolution: undo still returns the question to needs review and I can edit it by hand, but cannot re-extract it.
5. **Option count:** samples need not follow Selective format, so an extracted question may have 3, 4 or 5 options. Samples keep their own option count; generated questions follow the section config (four).
6. **Diagrams:** generated diagrams are SVG. Original questions use cropped images. Both are allowed in one paper.
7. **Auto-publish check on originals:** earlier D3 publishes papers that pass checks. Original questions from samples are covered by the sample's approval, not re-generated.

### Decisions on the open questions (final unless you object)
1. **Auto-approve scope:** one global setting for both parents, off by default; every change is logged with who made it. Two separate settings would make approval behave differently depending on who uploaded.
2. **Unverified answers:** no bulk "confirm all". Each is confirmed or edited individually, because these are the answers a child will be taught from. Questions the blind solve agrees with are cleared by auto-approve if you turn it on.
3. **Frontend host:** Render static site. One provider, no sleeping for static files, and no second account to manage.
4. **ZIP checking:** the browser uploads straight to the private quarantine area; FastAPI checks the entry list, count and declared sizes (a 50 MB ZIP fits in memory). The home script enforces the limits again while unpacking, because declared sizes in a ZIP can lie.
5. **Blur detection:** measured in the browser as a warning only, and flagged again at extraction if the AI cannot read a page.
6. **Virus scanning:** rely on Windows Defender real-time scanning on the home computer, and no extra tool. Files never run on Render, and the home script only reads them.
7. **Children's names:** reminder and tick box before saving, and the AI flags suspected names at review. A flagged name in text must be edited or marked "not a name"; a name inside a diagram image can be marked "accepted" by the admin, since an image cannot be edited.
8. **Diagram crops:** separate private bucket; learners can read a crop only through a question in a paper they are assigned.
9. **Re-run after approval:** accepted as impossible. Undo returns a question to review for manual edit.
10. **Removed uploader:** their uploads stay and keep their name.
11. **Storage ceiling:** warn at 80%, block uploads at 95%. Deleting originals after approval keeps usage low.
