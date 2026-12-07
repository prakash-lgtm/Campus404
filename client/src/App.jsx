import { useEffect, useState } from 'react';
import './App.css';

function App() {
  const [username, setUsername] = useState('student');
  const [labs, setLabs] = useState([]);
  const [selectedLabId, setSelectedLabId] = useState(null);
  const [levels, setLevels] = useState([]);
  const [selectedLevel, setSelectedLevel] = useState(null);
  const [code, setCode] = useState('');
  const [totalXp, setTotalXp] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    fetch('/api/labs')
      .then((res) => {
        if (!res.ok) throw new Error('Unable to reach Campus404 backend');
        return res.json();
      })
      .then((data) => {
        setLabs(data);
        if (data.length > 0) setSelectedLabId(data[0].id);
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!selectedLabId) return;
    fetch(`/api/labs/${selectedLabId}/levels`)
      .then((res) => res.json())
      .then((data) => {
        setLevels(data);
        if (data.length > 0) {
          setSelectedLevel(data[0]);
          setCode(data[0].broken_code || '');
          setResult(null);
        }
      })
      .catch((err) => setError(err.message));
  }, [selectedLabId]);

  const selectLevel = (lvl) => {
    setSelectedLevel(lvl);
    setCode(lvl.broken_code || '');
    setResult(null);
    setError('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!selectedLevel || !username.trim()) return;
    setSubmitting(true);
    setError('');
    try {
      const res = await fetch('/api/submissions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: username.trim(),
          level_id: selectedLevel.id,
          source_code: code,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Submission failed');
      setResult(data);
      if (typeof data.total_xp === 'number') setTotalXp(data.total_xp);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="campus-shell">
      <header className="campus-header">
        <div>
          <h1 className="campus-title">Campus404</h1>
          <p className="campus-subtitle">Interactive Debugging Challenge Arena</p>
        </div>
        <div className="campus-meta">
          <input
            aria-label="Student username"
            className="username-input"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="Username"
          />
          <span className="xp-pill">{totalXp} XP</span>
        </div>
      </header>

      {error && (
        <div className="status-box err" style={{ marginBottom: '1rem' }}>
          {error}
        </div>
      )}

      <div className="campus-grid">
        <aside className="panel">
          <h2 className="panel-heading">Labs</h2>
          {labs.map((lab) => (
            <button
              key={lab.id}
              type="button"
              className={`item-btn ${lab.id === selectedLabId ? 'active' : ''}`}
              onClick={() => setSelectedLabId(lab.id)}
            >
              <strong>{lab.name}</strong>
              <div style={{ fontSize: '0.8rem', color: '#8b949e' }}>
                {lab.level_count} challenge(s)
              </div>
            </button>
          ))}

          <h2 className="panel-heading" style={{ marginTop: '1.25rem' }}>
            Levels
          </h2>
          {levels.map((lvl) => (
            <button
              key={lvl.id}
              type="button"
              className={`item-btn ${selectedLevel?.id === lvl.id ? 'active' : ''}`}
              onClick={() => selectLevel(lvl)}
            >
              #{lvl.order_number} · {lvl.title}
            </button>
          ))}
        </aside>

        <main className="panel">
          {selectedLevel ? (
            <form onSubmit={handleSubmit}>
              <h2 style={{ marginTop: 0 }}>
                Level {selectedLevel.order_number}: {selectedLevel.title}
              </h2>
              <p style={{ color: '#8b949e', fontSize: '0.9rem' }}>
                Expected output: <code>{selectedLevel.expected_output}</code>
              </p>

              <textarea
                aria-label="Code solution editor"
                className="code-editor"
                value={code}
                onChange={(e) => setCode(e.target.value)}
              />

              <div className="submit-row">
                <button
                  type="button"
                  className="item-btn"
                  style={{ width: 'auto', margin: 0 }}
                  onClick={() => {
                    setCode(selectedLevel.broken_code || '');
                    setResult(null);
                  }}
                >
                  Reset Broken Code
                </button>
                <button
                  type="submit"
                  className="primary-btn"
                  disabled={submitting}
                >
                  {submitting ? 'Evaluating...' : 'Submit Fix'}
                </button>
              </div>

              {result && (
                <div className={`status-box ${result.accepted ? 'ok' : 'err'}`}>
                  <strong>{result.status}</strong>
                  {result.xp_awarded > 0 && (
                    <span> · +{result.xp_awarded} XP awarded</span>
                  )}
                  <pre style={{ margin: '0.5rem 0 0', whiteSpace: 'pre-wrap' }}>
                    {result.stdout}
                  </pre>
                  {result.hint && (
                    <p style={{ margin: '0.75rem 0 0', color: '#d29922' }}>
                      Hint: {result.hint}
                    </p>
                  )}
                </div>
              )}
            </form>
          ) : (
            <p style={{ color: '#8b949e' }}>
              Start the FastAPI backend to load debugging labs and challenges.
            </p>
          )}
        </main>
      </div>
    </div>
  );
}

export default App;
