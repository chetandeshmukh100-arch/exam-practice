// Small shared pieces of the interface.

// The mark is an answer-sheet bubble filled in, matching the option letters in the exam.
export function Logo() {
  return (
    <span className="logo">
      <svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true">
        <circle cx="15" cy="15" r="13" fill="none" stroke="#2547d0" strokeWidth="3" />
        <circle cx="15" cy="15" r="7.5" fill="#111c4a" />
        <path d="M11.5 15.2l2.4 2.4 4.6-5" fill="none" stroke="#ffc53d" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      Selective Practice
    </span>
  );
}

export function Ring({ percent, label, color }) {
  const r = 46;
  const c = 2 * Math.PI * r;
  const p = Math.max(0, Math.min(100, percent));
  return (
    <svg className="ring" viewBox="0 0 112 112" role="img" aria-label={`${label}: ${p}%`}>
      <circle cx="56" cy="56" r={r} fill="none" stroke="#e3e8f6" strokeWidth="11" />
      {p > 0 && <circle cx="56" cy="56" r={r} fill="none" stroke={color} strokeWidth="11" strokeLinecap="round"
                        strokeDasharray={`${(p / 100) * c} ${c}`} transform="rotate(-90 56 56)" />}
      <text x="56" y="64" textAnchor="middle">{p}%</text>
    </svg>
  );
}
