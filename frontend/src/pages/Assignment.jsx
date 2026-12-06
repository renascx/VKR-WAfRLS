import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, downloadSubmission, fmtDate } from "../api";
import { useAuth } from "../auth";
import { Loading, Notice } from "../components";

export default function Assignment() {
  const { id } = useParams();
  const { user } = useAuth();
  const a = useQuery({ queryKey: ["assignment", id], queryFn: () => api(`/assignments/${id}`) });
  if (a.isLoading || a.error) return <Loading query={a} />;
  const x = a.data;
  return (
    <>
      <p><Link to={`/courses/${x.course_id}`}>← К курсу</Link></p>
      <h1>{x.title}</h1>
      <div className="card">
        <p className="pre">{x.description || "Описание не указано."}</p>
        {x.criteria && <><h3>Критерии оценивания</h3><p className="pre">{x.criteria}</p></>}
        <p className="muted">Срок сдачи: {fmtDate(x.deadline)} · максимальный балл: {x.max_score}</p>
      </div>
      {user.role === "student" ? <StudentPart assignment={x} /> : <TeacherPart assignment={x} />}
    </>
  );
}

function StudentPart({ assignment }) {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["my-submission", assignment.id],
    queryFn: () => api(`/assignments/${assignment.id}/my-submission`),
  });
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError(""); setOk(""); setBusy(true);
    try {
      const form = new FormData();
      form.append("text", text);
      if (file) form.append("file", file);
      await api(`/assignments/${assignment.id}/submissions`, { method: "POST", form });
      setOk("Работа отправлена");
      setFile(null);
      e.target.reset();
      qc.invalidateQueries({ queryKey: ["my-submission", assignment.id] });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const s = q.data;
  const graded = s && s.score != null;
  return (
    <>
      <Loading query={q} />
      {s && (
        <div className="card">
          <h3>Ваша работа</h3>
          <p className="muted">
            Отправлена: {fmtDate(s.submitted_at)}{" "}
            <span className={`tag ${graded ? "ok" : "warn"}`}>{graded ? "Оценено" : "На проверке"}</span>
          </p>
          {s.text && <p className="pre">{s.text}</p>}
          {s.has_file && <button className="secondary" onClick={() => downloadSubmission(s.id)}>Скачать прикреплённый файл</button>}
          {graded && (
            <>
              <h3>Оценка: {s.score} из {assignment.max_score}</h3>
              {s.comment && <p className="pre">Комментарий преподавателя: {s.comment}</p>}
            </>
          )}
        </div>
      )}
      {!graded && (
        <form className="card" onSubmit={submit}>
          <h3>{s ? "Отправить исправленную версию" : "Сдать работу"}</h3>
          <Notice error={error} ok={ok} />
          <div className="field">
            <label>Текст ответа</label>
            <textarea value={text} onChange={(e) => setText(e.target.value)} />
          </div>
          <div className="field">
            <label>Файл (pdf, docx, txt, zip, изображения и др., до 10 МБ)</label>
            <input type="file" onChange={(e) => setFile(e.target.files[0] || null)} />
          </div>
          <button disabled={busy}>Отправить</button>
        </form>
      )}
    </>
  );
}

function TeacherPart({ assignment }) {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["submissions", assignment.id],
    queryFn: () => api(`/assignments/${assignment.id}/submissions`),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["submissions", assignment.id] });
  return (
    <>
      <h2>Сданные работы</h2>
      <Loading query={q} />
      {q.data?.length === 0 && <p className="muted">Пока никто не сдал работу.</p>}
      {q.data?.map((s) => <GradeCard key={s.id} s={s} max={assignment.max_score} onSaved={refresh} />)}
    </>
  );
}

function GradeCard({ s, max, onSaved }) {
  const [score, setScore] = useState(s.score ?? "");
  const [comment, setComment] = useState(s.comment ?? "");
  const [error, setError] = useState("");

  async function save(e) {
    e.preventDefault();
    setError("");
    try {
      await api(`/submissions/${s.id}/grade`, { method: "PATCH", body: { score: Number(score), comment } });
      onSaved();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="card">
      <div className="row between">
        <strong>{s.student_name}</strong>
        <span className="muted">{fmtDate(s.submitted_at)}</span>
      </div>
      {s.text && <p className="pre">{s.text}</p>}
      {s.has_file && <button className="secondary" onClick={() => downloadSubmission(s.id)}>Скачать файл</button>}
      <form className="inline" onSubmit={save} style={{ marginTop: ".8rem" }}>
        <div className="field" style={{ flex: "0 1 120px" }}>
          <label>Оценка (0–{max})</label>
          <input type="number" min="0" max={max} required value={score} onChange={(e) => setScore(e.target.value)} />
        </div>
        <div className="field" style={{ flex: "3 1 240px" }}>
          <label>Комментарий</label>
          <input value={comment} onChange={(e) => setComment(e.target.value)} />
        </div>
        <button>{s.score != null ? "Обновить оценку" : "Оценить"}</button>
        {s.score != null && <span className="tag ok">Оценено: {s.score}</span>}
        {error && <div className="notice err" style={{ flexBasis: "100%" }}>{error}</div>}
      </form>
    </div>
  );
}
