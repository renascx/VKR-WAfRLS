import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, fmtDate } from "../api";
import { useAuth } from "../auth";
import { Loading, Notice } from "../components";

export default function TestPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const t = useQuery({ queryKey: ["test", id], queryFn: () => api(`/tests/${id}`) });
  if (t.isLoading || t.error) return <Loading query={t} />;
  const test = t.data;
  return (
    <>
      <p><Link to={`/courses/${test.course_id}`}>← К курсу</Link></p>
      <h1>{test.title}</h1>
      <p className="muted">
        Максимум {test.max_score} баллов · {test.time_limit ? `${test.time_limit} мин.` : "без ограничения по времени"} · срок: {fmtDate(test.deadline)}
      </p>
      {test.can_manage ? <TeacherView test={test} /> : user.role === "student" && <StudentView test={test} />}
    </>
  );
}

function TeacherView({ test }) {
  const attempts = useQuery({ queryKey: ["attempts", test.id], queryFn: () => api(`/tests/${test.id}/attempts`) });
  return (
    <>
      <h2>Вопросы</h2>
      {test.questions.map((q, i) => (
        <div className="card" key={q.id}>
          <strong>{i + 1}. {q.text}</strong> <span className="tag">{q.points} б.</span>
          {q.options.length > 0 && <ul>{q.options.map((o) => <li key={o}>{o}</li>)}</ul>}
          <div className="muted">Верный ответ: {Array.isArray(q.correct_answer) ? q.correct_answer.join(", ") : q.correct_answer}</div>
        </div>
      ))}
      <h2>Результаты</h2>
      <Loading query={attempts} />
      {attempts.data?.length === 0 && <p className="muted">Тест ещё никто не проходил.</p>}
      {attempts.data?.length > 0 && (
        <table>
          <thead><tr><th>Студент</th><th>Завершён</th><th>Баллы</th></tr></thead>
          <tbody>
            {attempts.data.map((a) => (
              <tr key={a.id}>
                <td>{a.student_name}</td>
                <td>{a.finished_at ? fmtDate(a.finished_at) : "в процессе"}</td>
                <td>{a.finished_at ? `${a.score} из ${a.max_score}` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

function StudentView({ test }) {
  const qc = useQueryClient();
  const [attempt, setAttempt] = useState(test.my_attempt);
  const [answers, setAnswers] = useState({});
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [left, setLeft] = useState(null);

  const running = attempt && !attempt.finished_at && !result;

  useEffect(() => {
    if (!running || !test.time_limit) return;
    const end = new Date(attempt.started_at).getTime() + test.time_limit * 60000;
    const tick = () => setLeft(Math.max(0, Math.round((end - Date.now()) / 1000)));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [running, attempt?.started_at, test.time_limit]);

  async function start() {
    setError("");
    try {
      setAttempt(await api(`/tests/${test.id}/attempts`, { method: "POST" }));
    } catch (e) {
      setError(e.message);
    }
  }

  async function finish() {
    setError("");
    try {
      const r = await api(`/attempts/${attempt.id}/finish`, { method: "POST", body: { answers } });
      setResult(r);
      setAttempt(r);
      qc.invalidateQueries({ queryKey: ["notifications"] });
    } catch (e) {
      setError(e.message);
    }
  }

  useEffect(() => {
    if (running && left === 0) finish();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [left]);

  const toggle = (qid, opt) => {
    const cur = answers[qid] || [];
    setAnswers({ ...answers, [qid]: cur.includes(opt) ? cur.filter((x) => x !== opt) : [...cur, opt] });
  };

  if (attempt?.finished_at) {
    return (
      <div className="card">
        <h2>Тест завершён</h2>
        <p>Результат: <strong>{attempt.score} из {attempt.max_score}</strong></p>
        {result?.late && <p className="notice err">Время истекло, баллы не начислены.</p>}
      </div>
    );
  }

  if (!attempt) {
    return (
      <div className="card">
        <Notice error={error} />
        <p>Тест можно пройти только один раз. Если указано время, таймер запускается сразу после нажатия кнопки.</p>
        <button onClick={start}>Начать тест</button>
      </div>
    );
  }

  return (
    <>
      {left != null && <div className="card"><strong>Осталось: {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</strong></div>}
      <Notice error={error} />
      {test.questions.map((q, i) => (
        <div className="card" key={q.id}>
          <strong>{i + 1}. {q.text}</strong> <span className="tag">{q.points} б.</span>
          <div style={{ marginTop: ".5rem" }}>
            {q.type === "single" && q.options.map((o) => (
              <label key={o} style={{ display: "flex", gap: ".5rem", color: "inherit", fontSize: "1rem" }}>
                <input type="radio" style={{ width: "auto" }} name={`q${q.id}`} checked={answers[q.id] === o}
                       onChange={() => setAnswers({ ...answers, [q.id]: o })} /> {o}
              </label>
            ))}
            {q.type === "multiple" && q.options.map((o) => (
              <label key={o} style={{ display: "flex", gap: ".5rem", color: "inherit", fontSize: "1rem" }}>
                <input type="checkbox" style={{ width: "auto" }} checked={(answers[q.id] || []).includes(o)}
                       onChange={() => toggle(q.id, o)} /> {o}
              </label>
            ))}
            {q.type === "text" && (
              <input value={answers[q.id] || ""} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
            )}
          </div>
        </div>
      ))}
      <button onClick={() => window.confirm("Завершить тест и отправить ответы?") && finish()}>Завершить тест</button>
    </>
  );
}
