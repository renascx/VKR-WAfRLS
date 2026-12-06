import { useState } from "react";
import { api } from "../api";
import { Notice, toIso } from "../components";

const emptyQuestion = () => ({ text: "", type: "single", options: "", correct: "", points: 1 });

/** Конструктор теста: вопросы с одним ответом, несколькими ответами и текстовые. */
export default function TestBuilder({ courseId, onCreated }) {
  const [open, setOpen] = useState(false);
  const [meta, setMeta] = useState({ title: "", time_limit: "", deadline: "" });
  const [questions, setQuestions] = useState([emptyQuestion()]);
  const [error, setError] = useState("");

  const setQ = (i, patch) => setQuestions(questions.map((q, j) => (j === i ? { ...q, ...patch } : q)));
  const lines = (s) => s.split("\n").map((x) => x.trim()).filter(Boolean);

  async function submit(e) {
    e.preventDefault();
    setError("");
    try {
      const body = {
        title: meta.title,
        time_limit: meta.time_limit ? Number(meta.time_limit) : null,
        deadline: toIso(meta.deadline),
        questions: questions.map((q) => {
          const options = q.type === "text" ? [] : lines(q.options);
          let correct = q.correct;
          if (q.type === "multiple") correct = lines(q.correct);
          if (q.type === "single") correct = q.correct.trim();
          return { text: q.text, type: q.type, options, correct_answer: correct, points: Number(q.points) || 1 };
        }),
      };
      await api(`/courses/${courseId}/tests`, { method: "POST", body });
      setOpen(false);
      setMeta({ title: "", time_limit: "", deadline: "" });
      setQuestions([emptyQuestion()]);
      onCreated();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!open) return <button onClick={() => setOpen(true)}>Создать тест</button>;

  return (
    <form className="card" onSubmit={submit}>
      <h3>Новый тест</h3>
      <Notice error={error} />
      <div className="row">
        <div className="field" style={{ flex: "2 1 220px" }}>
          <label>Название</label>
          <input required value={meta.title} onChange={(e) => setMeta({ ...meta, title: e.target.value })} />
        </div>
        <div className="field" style={{ flex: "1 1 120px" }}>
          <label>Время, мин. (необязательно)</label>
          <input type="number" min="1" value={meta.time_limit} onChange={(e) => setMeta({ ...meta, time_limit: e.target.value })} />
        </div>
        <div className="field" style={{ flex: "1 1 180px" }}>
          <label>Срок (необязательно)</label>
          <input type="datetime-local" value={meta.deadline} onChange={(e) => setMeta({ ...meta, deadline: e.target.value })} />
        </div>
      </div>

      {questions.map((q, i) => (
        <div className="card" key={i} style={{ background: "#f9fafb" }}>
          <div className="row between">
            <strong>Вопрос {i + 1}</strong>
            {questions.length > 1 && (
              <button type="button" className="secondary" onClick={() => setQuestions(questions.filter((_, j) => j !== i))}>Убрать</button>
            )}
          </div>
          <div className="field">
            <label>Текст вопроса</label>
            <input required value={q.text} onChange={(e) => setQ(i, { text: e.target.value })} />
          </div>
          <div className="row">
            <div className="field" style={{ flex: "1 1 200px" }}>
              <label>Тип</label>
              <select value={q.type} onChange={(e) => setQ(i, { type: e.target.value, correct: "" })}>
                <option value="single">Один верный ответ</option>
                <option value="multiple">Несколько верных ответов</option>
                <option value="text">Текстовый ответ</option>
              </select>
            </div>
            <div className="field" style={{ flex: "0 1 100px" }}>
              <label>Баллы</label>
              <input type="number" min="1" value={q.points} onChange={(e) => setQ(i, { points: e.target.value })} />
            </div>
          </div>
          {q.type !== "text" && (
            <div className="field">
              <label>Варианты ответа (каждый с новой строки)</label>
              <textarea value={q.options} onChange={(e) => setQ(i, { options: e.target.value })} />
            </div>
          )}
          <div className="field">
            <label>
              {q.type === "multiple" ? "Верные ответы (каждый с новой строки, как в вариантах)" :
               q.type === "single" ? "Верный ответ (как в вариантах)" : "Верный ответ"}
            </label>
            {q.type === "multiple" ? (
              <textarea value={q.correct} onChange={(e) => setQ(i, { correct: e.target.value })} />
            ) : (
              <input value={q.correct} onChange={(e) => setQ(i, { correct: e.target.value })} />
            )}
          </div>
        </div>
      ))}
      <div className="row">
        <button type="button" className="secondary" onClick={() => setQuestions([...questions, emptyQuestion()])}>Добавить вопрос</button>
        <button>Сохранить тест</button>
        <button type="button" className="secondary" onClick={() => setOpen(false)}>Отмена</button>
      </div>
    </form>
  );
}
