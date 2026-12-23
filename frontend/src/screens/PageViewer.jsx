import { useEffect, useState } from "react";
import { imageUrl } from "../api";

// Shows the pages of an uploaded paper, one under another.
export default function PageViewer({ paperId, count, only }) {
  const [urls, setUrls] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    const made = [];
    (async () => {
      try {
        const wanted = only ?? Array.from({ length: count }, (_, i) => i + 1);
        for (const n of wanted) {
          const u = await imageUrl(`/api/papers/${paperId}/pages/${n}`);
          made.push(u);
          if (cancelled) return;
          setUrls([...made]);
        }
      } catch (e) {
        if (!cancelled) setError(e.message);
      }
    })();
    return () => { cancelled = true; made.forEach((u) => URL.revokeObjectURL(u)); };
  }, [paperId, count, JSON.stringify(only)]);

  return (
    <div className="viewer" aria-label="Question paper pages">
      {urls.map((u, i) => <img key={i} src={u} alt={`Page ${(only ?? [])[i] ?? i + 1} of ${count}`} />)}
      {urls.length < (only ? only.length : count) && !error && <p className="muted center-text">Loading…</p>}
      {error && <p className="error">{error}</p>}
    </div>
  );
}
