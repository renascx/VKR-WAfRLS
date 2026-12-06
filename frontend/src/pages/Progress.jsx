import { useQueries, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, fmtDate } from "../api";
import { Loading } from "../components";

const statusTag = {
  not_submitted: ["warn", "Не сдано"], submitted: ["", "На проверке"], graded: ["ok", "Оценено"],
  done: ["ok", "Пройден"], not_done: ["warn", "Не пройден"],
};

export default function Progress() {
  const courses = useQuery({ queryKey: ["courses", false], queryFn: () => api("/courses") });
  const progress = useQueries({
    queries: (courses.data || []).map((c) => ({
      queryKey: ["progress", c.id], queryFn: () => api(`/courses/${c.id}/progress`),
    })),
  });

  return (
    <>
      <h1>Успеваемость</h1>
      <Loading query={courses} />
      {courses.data?.length === 0 && <p className="muted">Вы пока не записаны ни на один курс.</p>}
      {courses.data?.map((c, i) => {
        const p = progress[i]?.data;
        return (
          <div className="card" key={c.id}>
            <div className="row between">
              <h3 style={{ margin: 0 }}><Link to={`/courses/${c.id}`}>{c.title}</Link></h3>
              <span>{p?.percent != null ? `${p.percent}%` : "нет оценок"}</span>
            </div>
            {p?.percent != null && <div className="progress" style={{ margin: ".5rem 0" }}><div style={{ width: `${p.percent}%` }} /></div>}
            {p && (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Задание или тест</th><th>Срок</th><th>Статус</th><th>Баллы</th><th>Комментарий</th></tr></thead>
                  <tbody>
                    {p.assignments.map((a) => (
                      <tr key={`a${a.id}`}>
                        <td><Link to={`/assignments/${a.id}`}>{a.title}</Link></td>
                        <td>{fmtDate(a.deadline)}</td>
                        <td><span className={`tag ${statusTag[a.status][0]}`}>{statusTag[a.status][1]}</span></td>
                        <td>{a.score != null ? `${a.score} из ${a.max_score}` : "—"}</td>
                        <td>{a.comment || ""}</td>
                      </tr>
                    ))}
                    {p.tests.map((t) => (
                      <tr key={`t${t.id}`}>
                        <td><Link to={`/tests/${t.id}`}>{t.title}</Link> <span className="muted">(тест)</span></td>
                        <td>—</td>
                        <td><span className={`tag ${statusTag[t.status][0]}`}>{statusTag[t.status][1]}</span></td>
                        <td>{t.score != null ? `${t.score} из ${t.max_score}` : "—"}</td>
                        <td />
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        );
      })}
    </>
  );
}
