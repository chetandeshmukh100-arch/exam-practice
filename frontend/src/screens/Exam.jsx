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

  // Keyboard: arrows to move, A-D to answer.
  useEffect(() => {
    const onKey = (e) => {
      if (view !== "question" || !current || e.target.tagName === "TEXTAREA") return;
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
  const header = (
    <div className="examhead">
      <span>{attempt.paper.title}</span>
      <span className={`timer ${low ? "low" : ""}`} aria-label="Time left">{formatClock(left ?? 0)}</span>
    </div>
  );
  const banner = offline && <div className="warn">Connection lost. Your answers are saved on this device and will send when you are back online.</div>;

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

  if (view === "review") {
    const { unanswered, flagged } = reviewSummary(questions);
    return (
      <div className="stack">
        {header}{banner}
        <div className="card">
          <h2>Review</h2>
          <p>{questions.length - unanswered.length} of {questions.length} answered.</p>
          {unanswered.length > 0 && <p className="warn">Not answered: {unanswered.join(", ")}</p>}
          {flagged.length > 0 && <p>Flagged for review: {flagged.join(", ")}</p>}
          {palette}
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
        <strong>Question {current.position} of {questions.length}</strong>
        <button className={current.flagged ? "flag on" : "flag"} onClick={toggleFlag}>
          {current.flagged ? "Flagged" : "Flag for review"}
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
            <span className="letter">{LETTERS[i]}</span> {pagesMode ? "" : text}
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
  return (
    <div className="stack">
      {header}{banner}
      {pagesMode ? (
        <div className="split">
          <PageViewer paperId={attempt.paper.id} count={attempt.paper.page_count} />
          <div className="stack side">{questionCard}{palette}</div>
        </div>
      ) : (
        <>{questionCard}{palette}</>
      )}
      <button className="link" onClick={openReview}>Go to review page</button>
    </div>
  );
}
