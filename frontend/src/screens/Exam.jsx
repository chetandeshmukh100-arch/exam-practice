import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import PageViewer from "./PageViewer";
import { LETTERS, clockOffsetMs, enqueue, formatClock, questionStatus, reviewSummary, secondsLeft } from "../exam-logic";

export default function Exam({ attemptId, onDone, onExit }) {
  const [attempt, setAttempt] = useState(null);
  const [questions, setQuestions] = useState([]);
  const [index, setIndex] = useState(0);
  const [view, setView] = useState("question"); // question | review
  const [left, setLeft] = useState(null);
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState(false);

  const offsetRef = useRef(0);
  const shownSince = useRef(Date.now());
  const outbox = useRef([]);
  const flushing = useRef(false);
  const finished = useRef(false);
  const storeKey = `outbox:${attemptId}`;

  const persist = () => localStorage.setItem(storeKey, JSON.stringify(outbox.current));

  const flush = useCallback(async () => {
    if (flushing.current) return;
    flushing.current = true;
    try {
      while (outbox.current.length) {
        const item = outbox.current[0];
        try {
          await api(`/api/attempts/${attemptId}/answers/${item.questionId}`, { method: "PUT", body: item.body });
        } catch (e) {
          if (e instanceof ApiError && (e.status === 409 || e.status === 404)) {
            outbox.current = []; // attempt finished or invalid: nothing more to send
            persist();
            setOffline(false);
            return;
          }
          if (e instanceof ApiError && e.status < 500) {
            outbox.current.shift(); // rejected for good (e.g. 422): drop it
            persist();
            continue;
          }
          setOffline(true);
          return;
        }
        outbox.current.shift();
        persist();
      }
      setOffline(false);
    } finally {
      flushing.current = false;
    }
  }, [attemptId]);

  const queue = (questionId, body) => {
    outbox.current = enqueue(outbox.current, { questionId, body });
    persist();
    flush();
  };

  const takeElapsed = () => {
    if (shownSince.current === null) return 0;
    const now = Date.now();
    const secs = Math.min((now - shownSince.current) / 1000, 600);
    shownSince.current = now;
    return Math.round(secs * 10) / 10;
  };

  const patchLocal = (id, patch, addSeconds = 0) =>
    setQuestions((qs) => qs.map((q) => (q.id === id ? { ...q, ...patch, seconds: q.seconds + addSeconds } : q)));

  // Load the attempt, restore any unsent saves.
  useEffect(() => {
    api(`/api/attempts/${attemptId}`).then((s) => {
      if (s.status !== "in_progress") return onDone(attemptId);
      offsetRef.current = clockOffsetMs(s.server_now, Date.now());
      setAttempt(s);
      setQuestions(s.questions);
      try { outbox.current = JSON.parse(localStorage.getItem(storeKey) || "[]"); } catch { outbox.current = []; }
      shownSince.current = Date.now();
      flush();
    }).catch((e) => setError(e.message));
  }, [attemptId]);

  // Retry unsent saves while offline.
  useEffect(() => {
    const t = setInterval(() => { if (outbox.current.length) flush(); }, 5000);
    return () => clearInterval(t);
  }, [flush]);

  const finish = useCallback(async () => {
    if (finished.current) return;
    finished.current = true;
    await flush();
    try { await api(`/api/attempts/${attemptId}/submit`, { method: "POST" }); } catch { /* server auto-submits at the deadline */ }
    localStorage.removeItem(storeKey);
    onDone(attemptId);
  }, [attemptId, flush, onDone]);

  // Countdown from the server deadline.
  useEffect(() => {
    if (!attempt) return;
    const tick = () => {
      const s = secondsLeft(attempt.deadline, offsetRef.current, Date.now());
      setLeft(s);
      if (s <= 0) finish();
    };
    tick();
    const t = setInterval(tick, 500);
    return () => clearInterval(t);
  }, [attempt, finish]);

  const current = questions[index];

  const goTo = (i) => {
    if (current && view === "question") {
      const secs = takeElapsed();
      if (secs > 0) { queue(current.id, { seconds_add: secs }); patchLocal(current.id, {}, secs); }
    }
    shownSince.current = Date.now();
    setIndex(i);
    setView("question");
  };

  const openReview = () => {
    if (current && view === "question") {
      const secs = takeElapsed();
      if (secs > 0) { queue(current.id, { seconds_add: secs }); patchLocal(current.id, {}, secs); }
    }
    shownSince.current = null; // clock stops on the review page
    setView("review");
  };

  const choose = (opt) => {
    const secs = takeElapsed();
    queue(current.id, { selected: opt, seconds_add: secs });
    patchLocal(current.id, { selected: opt }, secs);
  };

  const toggleFlag = () => {
    const secs = takeElapsed();
    queue(current.id, { flagged: !current.flagged, seconds_add: secs });
    patchLocal(current.id, { flagged: !current.flagged }, secs);
  };

  // Keyboard: arrows to move, the option letters to answer.
  useEffect(() => {
    const onKey = (e) => {
      if (view !== "question" || !current || e.target.tagName === "TEXTAREA" || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "ArrowRight" && index < questions.length - 1) goTo(index + 1);
      else if (e.key === "ArrowLeft" && index > 0) goTo(index - 1);
      else {
        const opt = LETTERS.indexOf(e.key.toUpperCase());
        if (opt >= 0 && opt < current.options.length && e.key.length === 1) choose(opt);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (error) return <p className="error">{error} <button onClick={onExit}>Back</button></p>;
  if (!attempt || !current) return <p className="center">Loading…</p>;

  const low = left !== null && left <= 60;
  const { unanswered, flagged } = reviewSummary(questions);
  const answered = questions.length - unanswered.length;
  const header = (
    <div className="examhead">
      <span>{attempt.paper.title}</span>
      <span className={`timer ${low ? "low" : ""}`} role="timer" aria-label="Time left">{formatClock(left ?? 0)}</span>
      <div className="progress" role="progressbar" aria-label="Questions answered" aria-valuemin={0} aria-valuemax={questions.length} aria-valuenow={answered}>
        <span style={{ width: `${(answered / questions.length) * 100}%` }} />
      </div>
    </div>
  );
  const banner = offline && <div className="warn" role="alert">Connection lost. Your answers are saved on this device and will send when you are back online.</div>;

  const palette = (
    <nav className="palette" aria-label="Questions">
      {questions.map((q, i) => (
        <button key={q.id} className={`${questionStatus(q)} ${view === "question" && i === index ? "here" : ""}`}
                onClick={() => goTo(i)} aria-label={`Question ${q.position}, ${questionStatus(q)}`}>
          {q.position}
        </button>
      ))}
    </nav>
  );
  const key = (
    <div className="key">
      <span style={{ "--swatch": "var(--brand)" }}>Answered {answered}</span>
      <span style={{ "--swatch": "var(--flag)" }}>Flagged {flagged.length}</span>
      <span style={{ "--swatch": "#fff" }}>Not answered {unanswered.length}</span>
    </div>
  );

  if (view === "review") {
    return (
      <div className="stack">
        {header}{banner}
        <div className="card stack">
          <h2>Check before you submit</h2>
          <p>You have answered {answered} of {questions.length}. Choose a number to go back to that question.</p>
          {unanswered.length > 0 && <p className="warn">Not answered: {unanswered.join(", ")}</p>}
          {flagged.length > 0 && <p>Flagged for review: {flagged.join(", ")}</p>}
          <div>{palette}{key}</div>
          <div className="row">
            <button onClick={() => goTo(Math.min(index, questions.length - 1))}>Back to questions</button>
            {!confirming
              ? <button className="primary" onClick={() => setConfirming(true)}>Submit paper</button>
              : <span className="row">Submit and finish? <button className="primary" onClick={finish}>Yes, submit</button> <button onClick={() => setConfirming(false)}>Not yet</button></span>}
          </div>
        </div>
      </div>
    );
  }

  const last = index === questions.length - 1;
  const pagesMode = attempt.paper.kind === "pages";
  const questionCard = (
    <div className="card">
      <div className="row">
        <h2>Question {current.position} of {questions.length}</h2>
        <button className={current.flagged ? "flag on" : "flag"} aria-pressed={current.flagged} onClick={toggleFlag}>
          {current.flagged ? "⚑ Flagged" : "⚐ Flag for review"}
        </button>
      </div>
      {!pagesMode && <p className="stem">{current.stem}</p>}
      {!pagesMode && current.figure_page && (
        <PageViewer key={current.figure_page} paperId={attempt.paper.id} count={attempt.paper.page_count} only={[current.figure_page]} />
      )}
      {pagesMode && <p className="muted">Read the question on the pages, then choose your answer.</p>}
      <div className={pagesMode ? "options letters" : "options"} role="radiogroup">
        {current.options.map((text, i) => (
          <button key={i} role="radio" aria-checked={current.selected === i}
                  className={`option ${current.selected === i ? "picked" : ""}`} onClick={() => choose(i)}>
            <span className="bubble">{LETTERS[i]}</span>{!pagesMode && <span>{text}</span>}
          </button>
        ))}
      </div>
      <div className="row">
        <button disabled={index === 0} onClick={() => goTo(index - 1)}>Previous</button>
        {last
          ? <button className="primary" onClick={openReview}>Review answers</button>
          : <button className="primary" onClick={() => goTo(index + 1)}>Next</button>}
      </div>
    </div>
  );
  const navigator = (
    <div className="card">
      {palette}
      {key}
      <div style={{ marginTop: 14 }}><button style={{ width: "100%" }} onClick={openReview}>Finish and review</button></div>
    </div>
  );
  return (
    <div className="stack">
      {header}{banner}
      {pagesMode ? (
        <div className="exam-grid pages">
          <PageViewer paperId={attempt.paper.id} count={attempt.paper.page_count} />
          <div className="side">{questionCard}{navigator}</div>
        </div>
      ) : (
        <div className="exam-grid">{questionCard}<div className="side">{navigator}</div></div>
      )}
      <p className="hint"><kbd>A</kbd> to <kbd>{LETTERS[current.options.length - 1]}</kbd> to answer, <kbd>←</kbd> <kbd>→</kbd> to move</p>
    </div>
  );
}
