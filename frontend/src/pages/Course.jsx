import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, fmtDate } from "../api";
import { useAuth } from "../auth";
import { InlineForm, Loading, Notice, toIso } from "../components";
import TestBuilder from "./TestBuilder";

export default function Course() {
  const { id } = useParams();
  const { user } = useAuth();
  const qc = useQueryClient();
  const course = useQuery({ queryKey: ["course", id], queryFn: () => api(`/courses/${id}`) });
  const manage = course.data && (user.role === "admin" || course.data.teacher_id === user.id);
  const refresh = () => qc.invalidateQueries({ queryKey: ["course", id] });
  const [tab, setTab] = useState("content");

  if (course.isLoading || course.error) return <Loading query={course} />;
  const c = course.data;

  return (
    <>
      <div className="row between">
        <h1>{c.title}</h1>
        {c.is_archived && <span className="tag warn">Курс в архиве</span>}
      </div>
      <p className="pre">{c.description}</p>

      {manage && (
        <div className="row" style={{ marginBottom: "1rem" }}>
          {[["content", "Содержание"], ["students", "Студенты"], ["stats", "Успеваемость"]].map(([k, t]) => (
            <button key={k} className={tab === k ? "" : "secondary"} onClick={() => setTab(k)}>{t}</button>
          ))}
        </div>
      )}

      {tab === "content" && <Content course={c} manage={manage} refresh={refresh} />}
      {tab === "students" && manage && <Students courseId={id} />}
      {tab === "stats" && manage && <Stats courseId={id} />}
    </>
  );
}

function Content({ course, manage, refresh }) {
  const post = (path, body) => api(path, { method: "POST", body }).then(refresh);
  return (
    <>
      <h2>Разделы и уроки</h2>
      {course.sections.length === 0 && <p className="muted">Содержимое пока не добавлено.</p>}
      {course.sections.map((s) => (
        <div className="card" key={s.id}>
          <div className="row between">
            <h3 style={{ margin: 0 }}>{s.title}</h3>
            {manage && (
              <button className="secondary danger" onClick={() =>
                window.confirm("Удалить раздел вместе с уроками?") &&
                api(`/sections/${s.id}`, { method: "DELETE" }).then(refresh)}>
                Удалить раздел
              </button>
            )}
          </div>
          {s.lessons.map((l) => (
            <div key={l.id} style={{ margin: ".8rem 0 0 .5rem" }}>
              <strong>{l.title}</strong>
              {l.content && <div className="pre muted">{l.content}</div>}
              <ul style={{ margin: ".3rem 0" }}>
                {l.materials.map((m) => (
                  <li key={m.id}>
                    <span className="tag">{m.type === "link" ? "ссылка" : m.type === "video" ? "видео" : "текст"}</span>{" "}
                    {m.type === "text" ? (
                      <><strong>{m.title}</strong>: <span className="pre">{m.url_or_path}</span></>
                    ) : (
                      <a href={m.url_or_path} target="_blank" rel="noreferrer noopener">{m.title}</a>
                    )}
                  </li>
                ))}
              </ul>
              {manage && (
                <InlineForm
                  submitText="Добавить материал"
                  fields={[
                    { name: "type", label: "Тип", type: "select", default: "link",
                      options: [["link", "Ссылка (в т.ч. на онлайн-занятие)"], ["video", "Видео"], ["text", "Текст"]] },
                    { name: "title", label: "Название", required: true },
                    { name: "url_or_path", label: "Ссылка или текст", required: true },
                  ]}
                  onSubmit={(v) => post(`/lessons/${l.id}/materials`, v)}
                />
              )}
            </div>
          ))}
          {manage && (
            <div style={{ marginTop: "1rem" }}>
              <InlineForm
                submitText="Добавить урок"
                fields={[
                  { name: "title", label: "Название урока", required: true },
                  { name: "content", label: "Описание" },
                ]}
                onSubmit={(v) => post(`/sections/${s.id}/lessons`, { ...v, position: s.lessons.length + 1 })}
              />
            </div>
          )}
        </div>
      ))}
      {manage && (
        <div className="card">
          <InlineForm
            submitText="Добавить раздел"
            fields={[{ name: "title", label: "Название раздела", required: true }]}
            onSubmit={(v) => post(`/courses/${course.id}/sections`, { ...v, position: course.sections.length + 1 })}
          />
        </div>
      )}

      <h2>Задания</h2>
      {course.assignments.length === 0 && <p className="muted">Заданий нет.</p>}
      {course.assignments.map((a) => (
        <div className="card row between" key={a.id}>
          <div>
            <Link to={`/assignments/${a.id}`}><strong>{a.title}</strong></Link>
            <div className="muted">Срок: {fmtDate(a.deadline)} · максимум {a.max_score}</div>
          </div>
        </div>
      ))}
      {manage && !course.is_archived && (
        <div className="card">
          <h3>Новое задание</h3>
          <InlineForm
            submitText="Создать задание"
            fields={[
              { name: "title", label: "Название", required: true },
              { name: "description", label: "Описание" },
              { name: "criteria", label: "Критерии оценивания" },
              { name: "deadline", label: "Срок сдачи", type: "datetime-local" },
              { name: "max_score", label: "Макс. балл", type: "number", default: "100" },
            ]}
            onSubmit={(v) =>
              post(`/courses/${course.id}/assignments`, {
                title: v.title, description: v.description, criteria: v.criteria || null,
                deadline: toIso(v.deadline), max_score: Number(v.max_score) || 100,
              })}
          />
        </div>
      )}

      <h2>Тесты</h2>
      {course.tests.length === 0 && <p className="muted">Тестов нет.</p>}
      {course.tests.map((t) => (
        <div className="card" key={t.id}>
          <Link to={`/tests/${t.id}`}><strong>{t.title}</strong></Link>
          <div className="muted">
            {t.time_limit ? `Ограничение: ${t.time_limit} мин.` : "Без ограничения по времени"} · срок: {fmtDate(t.deadline)}
          </div>
        </div>
      ))}
      {manage && !course.is_archived && <TestBuilder courseId={course.id} onCreated={refresh} />}
    </>
  );
}

function Students({ courseId }) {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["students", courseId], queryFn: () => api(`/courses/${courseId}/students`) });
  const groups = useQuery({ queryKey: ["groups"], queryFn: () => api("/groups") });
  const [msg, setMsg] = useState("");
  const refresh = () => qc.invalidateQueries({ queryKey: ["students", courseId] });

  async function enroll(body) {
    setMsg("");
    const r = await api(`/courses/${courseId}/students`, { method: "POST", body });
    setMsg(`Добавлено: ${r.added}, уже были записаны: ${r.already_enrolled}`);
    refresh();
  }

  return (
    <>
      <h2>Состав студентов</h2>
      <Notice ok={msg} />
      <div className="card">
        <h3>Записать студента по email</h3>
        <InlineForm submitText="Записать" fields={[{ name: "email", label: "Email студента", type: "email", required: true }]}
                    onSubmit={(v) => enroll({ email: v.email })} />
        <h3>Записать всю группу</h3>
        <InlineForm submitText="Записать группу"
                    fields={[{ name: "group_id", label: "Группа", type: "select", default: "",
                      options: [["", "Выберите…"], ...(groups.data || []).map((g) => [g.id, g.name])] }]}
                    onSubmit={(v) => v.group_id ? enroll({ group_id: Number(v.group_id) }) : Promise.reject(new Error("Выберите группу"))} />
      </div>
      <Loading query={list} />
      <div className="table-wrap">
        <table>
          <thead><tr><th>ФИО</th><th>Email</th><th>Записан</th><th /></tr></thead>
          <tbody>
            {list.data?.map((s) => (
              <tr key={s.id}>
                <td>{s.full_name}</td><td>{s.email}</td><td>{fmtDate(s.enrolled_at)}</td>
                <td>
                  <button className="secondary" onClick={() =>
                    window.confirm(`Отчислить ${s.full_name} с курса?`) &&
                    api(`/courses/${courseId}/students/${s.id}`, { method: "DELETE" }).then(refresh)}>
                    Отчислить
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Stats({ courseId }) {
  const q = useQuery({ queryKey: ["stats", courseId], queryFn: () => api(`/courses/${courseId}/stats`) });
  const pct = (v) => (v == null ? "—" : `${v}%`);
  return (
    <>
      <h2>Успеваемость по студентам</h2>
      <Loading query={q} />
      {q.data && (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Студент</th><th>Группа</th><th>Сдано / оценено</th><th>Средний % по заданиям</th><th>Тесты</th><th>Средний % по тестам</th></tr>
              </thead>
              <tbody>
                {q.data.students.map((s) => (
                  <tr key={s.student_id}>
                    <td>{s.full_name}</td><td>{s.group || "—"}</td>
                    <td>{s.submitted} из {s.assignments_total} / {s.graded}</td>
                    <td>{pct(s.avg_assignment_percent)}</td>
                    <td>{s.tests_done} из {s.tests_total}</td>
                    <td>{pct(s.avg_test_percent)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h2>По группам</h2>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Группа</th><th>Студентов</th><th>Средний % по заданиям</th></tr></thead>
              <tbody>
                {q.data.groups.map((g) => (
                  <tr key={g.group}><td>{g.group}</td><td>{g.students}</td><td>{pct(g.avg_assignment_percent)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
