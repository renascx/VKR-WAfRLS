import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { useAuth } from "../auth";
import { InlineForm, Loading, Notice } from "../components";

export default function Courses() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [showHidden, setShowHidden] = useState(false);
  const query = useQuery({
    queryKey: ["courses", showHidden],
    queryFn: () => api(`/courses${showHidden ? "?include_hidden=true" : ""}`),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["courses"] });

  const hide = useMutation({
    mutationFn: ({ id, is_hidden }) =>
      api(`/courses/${id}/visibility`, { method: "PATCH", body: { is_hidden } }),
    onSuccess: refresh,
  });
  const archive = useMutation({
    mutationFn: ({ id, restore }) =>
      api(`/courses/${id}/archive?restore=${restore}`, { method: "POST" }),
    onSuccess: refresh,
  });

  return (
    <>
      <h1>{user.role === "student" ? "Мои курсы" : user.role === "teacher" ? "Мои курсы" : "Каталог курсов"}</h1>
      {user.role === "teacher" && (
        <div className="card">
          <h3>Новый курс</h3>
          <InlineForm
            submitText="Создать"
            fields={[
              { name: "title", label: "Название", required: true },
              { name: "description", label: "Описание" },
            ]}
            onSubmit={async (v) => {
              await api("/courses", { method: "POST", body: v });
              refresh();
            }}
          />
        </div>
      )}
      {user.role === "student" && (
        <label style={{ display: "flex", gap: ".4rem", alignItems: "center" }}>
          <input type="checkbox" style={{ width: "auto" }} checked={showHidden}
                 onChange={(e) => setShowHidden(e.target.checked)} />
          Показывать скрытые курсы
        </label>
      )}
      <Loading query={query} />
      <Notice error={hide.error?.message || archive.error?.message} />
      {query.data?.length === 0 && (
        <p className="muted">
          {user.role === "student" ? "Вы пока не записаны ни на один курс." : "Курсов пока нет."}
        </p>
      )}
      <div className="grid">
        {query.data?.map((c) => (
          <div className="card" key={c.id}>
            <h3><Link to={`/courses/${c.id}`}>{c.title}</Link></h3>
            <p className="muted">{c.description || "Без описания"}</p>
            <div className="row">
              {c.is_archived && <span className="tag warn">В архиве</span>}
              {c.is_hidden && <span className="tag">Скрыт</span>}
              {user.role === "student" && (
                <button className="secondary"
                        onClick={() => hide.mutate({ id: c.id, is_hidden: !c.is_hidden })}>
                  {c.is_hidden ? "Вернуть в список" : "Скрыть"}
                </button>
              )}
              {user.role !== "student" && (
                <button className="secondary"
                        onClick={() => archive.mutate({ id: c.id, restore: c.is_archived })}>
                  {c.is_archived ? "Вернуть из архива" : "В архив"}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </>
  );
}
