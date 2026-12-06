import { useState } from "react";

export function Notice({ error, ok }) {
  if (!error && !ok) return null;
  return <div className={`notice ${error ? "err" : "ok"}`}>{error || ok}</div>;
}

export function Loading({ query }) {
  if (query.isLoading) return <p className="muted">Загрузка…</p>;
  if (query.error) return <Notice error={query.error.message} />;
  return null;
}

/**
 * Небольшая форма в одну строку.
 * fields: [{ name, label, type, required, options, placeholder }]
 */
export function InlineForm({ fields, onSubmit, submitText = "Добавить" }) {
  const empty = Object.fromEntries(fields.map((f) => [f.name, f.default ?? ""]));
  const [values, setValues] = useState(empty);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await onSubmit(values);
      setValues(empty);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="inline" onSubmit={submit}>
      {fields.map((f) => (
        <div className="field" key={f.name}>
          <label>{f.label}</label>
          {f.type === "select" ? (
            <select
              value={values[f.name]}
              onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
            >
              {f.options.map(([v, t]) => (
                <option key={v} value={v}>{t}</option>
              ))}
            </select>
          ) : (
            <input
              type={f.type || "text"}
              required={f.required}
              placeholder={f.placeholder}
              value={values[f.name]}
              onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
            />
          )}
        </div>
      ))}
      <button disabled={busy}>{submitText}</button>
      {error && <div className="notice err" style={{ flexBasis: "100%" }}>{error}</div>}
    </form>
  );
}

export const roleName = { student: "Студент", teacher: "Преподаватель", admin: "Администратор" };

export const toIso = (local) => (local ? new Date(local).toISOString() : null);
