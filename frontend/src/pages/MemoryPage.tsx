import { useCallback, useEffect, useState, type FormEvent } from "react";
import { MEMORIES_CHANGED } from "../api/actions";
import {
  CATEGORY_LABEL,
  createMemory,
  deleteMemory,
  listMemories,
  MEMORY_CATEGORIES,
  MEMORY_EXPORT_URL,
  updateMemory,
  type Memory,
  type MemoryCategory,
} from "../api/memories";
import { Icon } from "../components/Icon";

function CategorySelect({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) {
  return (
    <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      {MEMORY_CATEGORIES.map((c) => (
        <option key={c} value={c}>
          {CATEGORY_LABEL[c]}
        </option>
      ))}
    </select>
  );
}

function MemoryRow({ memory, onChanged }: { memory: Memory; onChanged: () => void }) {
  const [editing, setEditing] = useState(false);
  const [content, setContent] = useState(memory.content);
  const [category, setCategory] = useState<MemoryCategory>(memory.category);
  const [sensitive, setSensitive] = useState(memory.sensitive);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setEditing(false);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  if (editing) {
    return (
      <li className="memory-row editing">
        <textarea
          aria-label="Memory text"
          value={content}
          maxLength={1000}
          rows={2}
          onChange={(e) => setContent(e.target.value)}
        />
        <div className="memory-edit-bar">
          <CategorySelect label="Category" value={category} onChange={(v) => setCategory(v as MemoryCategory)} />
          <label className="inline-check">
            <input type="checkbox" checked={sensitive} onChange={(e) => setSensitive(e.target.checked)} />
            Sensitive
          </label>
          <button
            type="button"
            className="button primary"
            disabled={busy || !content.trim()}
            onClick={() => void run(() => updateMemory(memory.id, { content: content.trim(), category, sensitive }))}
          >
            Save
          </button>
          <button type="button" className="button" disabled={busy} onClick={() => setEditing(false)}>
            Cancel
          </button>
        </div>
        {error && <p className="action-error">{error}</p>}
      </li>
    );
  }

  return (
    <li className="memory-row">
      <div className="memory-main">
        <span className="memory-text">
          {memory.sensitive && (
            <span className="memory-lock" title="Sensitive: never sent to any AI">
              🔒{" "}
            </span>
          )}
          {memory.content}
        </span>
        <span className="task-meta">
          {CATEGORY_LABEL[memory.category]} · {new Date(memory.updated_at).toLocaleDateString()}
        </span>
      </div>
      <div className="task-actions">
        <button type="button" className="icon-button" disabled={busy} onClick={() => setEditing(true)}>
          Edit
        </button>
        <button
          type="button"
          className="icon-button danger"
          aria-label={`Delete memory "${memory.content}"`}
          disabled={busy}
          onClick={() => {
            if (window.confirm(`Forget "${memory.content}"?`)) void run(() => deleteMemory(memory.id));
          }}
        >
          <Icon name="trash" size={18} />
        </button>
      </div>
      {error && <p className="action-error">{error}</p>}
    </li>
  );
}

/** Everything Alexa remembers. The user can add, edit, delete and export it all. */
export function MemoryPage() {
  const [memories, setMemories] = useState<Memory[]>([]);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [content, setContent] = useState("");
  const [category, setCategory] = useState<MemoryCategory>("other");
  const [busy, setBusy] = useState(false);

  const reload = useCallback(async () => {
    try {
      setMemories(await listMemories({ q: query.trim(), category: filter }));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load memories");
    } finally {
      setLoading(false);
    }
  }, [query, filter]);

  useEffect(() => {
    const timer = setTimeout(() => void reload(), 250); // wait for typing to pause
    const onChange = () => void reload();
    window.addEventListener(MEMORIES_CHANGED, onChange);
    return () => {
      clearTimeout(timer);
      window.removeEventListener(MEMORIES_CHANGED, onChange);
    };
  }, [reload]);

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!content.trim()) return;
    setBusy(true);
    try {
      await createMemory({ content: content.trim(), category });
      setContent("");
      await reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack page">
      <section className="card">
        <h2 className="section-title">Add something to remember</h2>
        <form className="memory-form" onSubmit={add}>
          <input
            aria-label="New memory"
            placeholder="e.g. Mujhe chai bina cheeni pasand hai"
            value={content}
            maxLength={1000}
            onChange={(e) => setContent(e.target.value)}
          />
          <CategorySelect label="New memory category" value={category} onChange={(v) => setCategory(v as MemoryCategory)} />
          <button type="submit" className="button primary" disabled={busy || !content.trim()}>
            Save
          </button>
        </form>
        <p className="muted small">
          Or say “yaad rakhna ke …”. Passwords, bank, health and similar details are marked 🔒 sensitive: they
          stay on this computer and are never sent to any AI.
        </p>
      </section>

      <section className="card">
        <div className="memory-toolbar">
          <input
            type="search"
            aria-label="Search memories"
            placeholder="Search…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <select aria-label="Filter by category" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">All categories</option>
            {MEMORY_CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {CATEGORY_LABEL[c]}
              </option>
            ))}
          </select>
          <a className="button" href={MEMORY_EXPORT_URL} download>
            Export
          </a>
        </div>
        {error && <p className="action-error">{error}</p>}
        {!loading && memories.length === 0 && (
          <p className="muted">{query || filter ? "Nothing found." : "Alexa doesn't remember anything yet."}</p>
        )}
        <ul className="task-list">
          {memories.map((memory) => (
            <MemoryRow key={`${memory.id}-${memory.updated_at}`} memory={memory} onChanged={() => void reload()} />
          ))}
        </ul>
      </section>
    </div>
  );
}
