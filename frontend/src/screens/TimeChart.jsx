import { useEffect, useRef, useState } from "react";
import { formatClock } from "../exam-logic";
import { outcome } from "../summary-logic";

const COLOURS = { Correct: "#147a46", Incorrect: "#c0362c", "Not answered": "#9aa3bd" };
const MARKS = { Correct: "✓", Incorrect: "✗", "Not answered": "–" }; // so colour is not the only signal

// Time spent on each question. Choosing a bar jumps to that question.
export default function TimeChart({ questions, onPick }) {
  const [active, setActive] = useState(null);
  // Draw at the real width so the labels stay readable on a phone.
  const box = useRef(null);
  const [width, setWidth] = useState(1000);
  useEffect(() => {
    const seen = new ResizeObserver(([e]) => setWidth(Math.max(240, Math.round(e.contentRect.width))));
    seen.observe(box.current);
    return () => seen.disconnect();
  }, []);
  const max = Math.max(1, ...questions.map((q) => q.seconds));
  const height = 180, base = 150, left = 44;
  const slot = (width - left) / questions.length;
  const bar = Math.min(26, slot * 0.65);
  const every = slot >= 20 ? 1 : 5; // thin the question numbers when bars are close
  const describe = (q) => `Question ${q.position}: ${formatClock(q.seconds)}, ${outcome(q).toLowerCase()}`;

  return (
    <div className="chart" ref={box}>
      <svg viewBox={`0 0 ${width} ${height}`} role="group" aria-label="Time spent on each question">
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line x1={left} x2={width} y1={base - f * 130} y2={base - f * 130} stroke="#dbe1f1" />
            <text x={left - 8} y={base - f * 130 + 4} textAnchor="end">{formatClock(max * f)}</text>
          </g>
        ))}
        {questions.map((q, i) => {
          const x = left + i * slot + (slot - bar) / 2;
          const h = Math.max(q.seconds > 0 ? 3 : 0, (q.seconds / max) * 130);
          const r = Math.min(4, h, bar / 2);
          const label = every === 1 || q.position % every === 0;
          return (
            <g key={q.position} tabIndex={0} role="button" aria-label={describe(q)}
               onMouseEnter={() => setActive(q)} onMouseLeave={() => setActive(null)}
               onFocus={() => setActive(q)} onBlur={() => setActive(null)} onClick={() => onPick(q.position)}
               onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(q.position); } }}>
              <rect className="hit" x={left + i * slot} y={0} width={slot} height={height} />
              {h > 0 && <path pointerEvents="none" fill={COLOURS[outcome(q)]}
                              d={`M${x} ${base}v${r - h}q0 ${-r} ${r} ${-r}h${bar - 2 * r}q${r} 0 ${r} ${r}v${h - r}z`} />}
              {label && <text pointerEvents="none" x={x + bar / 2} y={base + 14} textAnchor="middle">{q.position}</text>}
              {every === 1 && <text pointerEvents="none" x={x + bar / 2} y={base + 28} textAnchor="middle">{MARKS[outcome(q)]}</text>}
            </g>
          );
        })}
      </svg>
      <p className="tip muted" aria-live="polite">{active ? describe(active) : "Point at a bar to see the time. Choose it to jump to that question."}</p>
      <div className="key">
        {Object.entries(COLOURS).map(([name, c]) => <span key={name} style={{ "--swatch": c }}>{MARKS[name]} {name}</span>)}
      </div>
    </div>
  );
}
