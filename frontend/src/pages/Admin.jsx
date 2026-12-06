import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { useAuth } from "../auth";
import { InlineForm, Loading, Notice, roleName } from "../components";

export default function Admin() {
  const qc = useQueryClient();
  const { user: me } = useAuth();
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users") });
  const groups = useQuery({ queryKey: ["groups"], queryFn: () => api("/groups") });
  const overview = useQuery({ queryKey: ["overview"], queryFn: () => api("/stats/overview") });
  const [msg, setMsg] = useState({ ok: "", error: "" });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["users"] });
    qc.invalidateQueries({ queryKey: ["groups"] });
    qc.invalidateQueries({ queryKey: ["overview"] });
  };
  const run = async (fn, ok) => {
    setMsg({ ok: "", error: "" });
    try {
      await fn();
      if (ok) setMsg({ ok, error: "" });
      refresh();
    } catch (e) {
      setMsg({ ok: "", error: e.message });
    }
  };
  const groupName = (id) => groups.data?.find((g) => g.id === id)?.name || "—";
  const o = overview.data;

  return (
    <>
      <h1>Администрирование</h1>
      <Notice {...msg} />

      <h2>Сводная статистика</h2>
      <Loading query={overview} />
      {o && (
        <div className="grid">
          {[
            ["Пользователей", o.users_total],
            ["Студентов / преподавателей / админов", `${o.users.student || 0} / ${o.users.teacher || 0} / ${o.users.admin || 0}`],
            ["Курсов (в архиве)", `${o.courses} (${o.courses_archived})`],
            ["Записей на курсы", o.enrollments],
            ["Заданий", o.assignments],
            ["Сдач (оценено)", `${o.submissions} (${o.submissions_graded})`],
          ].map(([t, v]) => (
            <div className="card" key={t}><div className="muted">{t}</div><strong style={{ fontSize: "1.4rem" }}>{v}</strong></div>
          ))}
        </div>
      )}

      <h2>Группы</h2>
      <div className="card">
        <InlineForm submitText="Создать группу" fields={[{ name: "name", label: "Название группы", required: true }]}
                    onSubmit={async (v) => { await api("/groups", { method: "POST", body: v }); refresh(); }} />
        <p className="muted">{groups.data?.map((g) => g.name).join(", ") || "Групп пока нет"}</p>
      </div>

      <h2>Новый пользователь</h2>
      <div className="card">
        <InlineForm submitText="Создать"
          fields={[
            { name: "full_name", label: "ФИО", required: true },
            { name: "email", label: "Email", type: "email", required: true },
            { name: "password", label: "Пароль (от 8 символов)", type: "password", required: true },
            { name: "role", label: "Роль", type: "select", default: "student",
              options: [["student", "Студент"], ["teacher", "Преподаватель"], ["admin", "Администратор"]] },
            { name: "group_id", label: "Группа", type: "select", default: "",
              options: [["", "Без группы"], ...(groups.data || []).map((g) => [g.id, g.name])] },
          ]}
          onSubmit={async (v) => {
            await api("/users", { method: "POST", body: { ...v, group_id: v.group_id ? Number(v.group_id) : null } });
            refresh();
          }} />
      </div>

      <h2>Пользователи</h2>
      <Loading query={users} />
      <div className="table-wrap">
        <table>
          <thead><tr><th>ФИО / email</th><th>Роль</th><th>Группа</th><th>Статус</th><th>Действия</th></tr></thead>
          <tbody>
            {users.data?.map((u) => (
              <tr key={u.id}>
                <td>{u.full_name}<div className="muted">{u.email}</div></td>
                <td>
                  <select value={u.role} disabled={u.id === me.id}
                          onChange={(e) => run(() => api(`/users/${u.id}`, { method: "PATCH", body: { role: e.target.value } }))}>
                    {Object.entries(roleName).map(([v, t]) => <option key={v} value={v}>{t}</option>)}
                  </select>
                </td>
                <td>
                  <select value={u.group_id ?? ""}
                          onChange={(e) => run(() => api(`/users/${u.id}`, { method: "PATCH", body: { group_id: e.target.value ? Number(e.target.value) : null } }))}>
                    <option value="">{groupName(null)}</option>
                    {groups.data?.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
                  </select>
                </td>
                <td><span className={`tag ${u.is_active ? "ok" : "err"}`}>{u.is_active ? "Активен" : "Заблокирован"}</span></td>
                <td>
                  <div className="row">
                    {u.id !== me.id && (
                      <button className="secondary" onClick={() => run(() => api(`/users/${u.id}`, { method: "PATCH", body: { is_active: !u.is_active } }))}>
                        {u.is_active ? "Заблокировать" : "Разблокировать"}
                      </button>
                    )}
                    <button className="secondary" onClick={() => {
                      const p = window.prompt(`Новый пароль для ${u.full_name} (от 8 символов):`);
                      if (p) run(() => api(`/users/${u.id}/reset-password`, { method: "POST", body: { new_password: p } }), "Пароль изменён");
                    }}>Сбросить пароль</button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
