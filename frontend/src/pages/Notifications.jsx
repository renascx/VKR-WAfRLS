import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, fmtDate } from "../api";
import { Loading } from "../components";

export default function Notifications() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["notifications", "all"], queryFn: () => api("/notifications") });
  const refresh = () => qc.invalidateQueries({ queryKey: ["notifications"] });
  const read = useMutation({ mutationFn: (id) => api(`/notifications/${id}/read`, { method: "PATCH" }), onSuccess: refresh });
  const readAll = useMutation({ mutationFn: () => api("/notifications/read-all", { method: "POST" }), onSuccess: refresh });
  const unread = q.data?.filter((n) => !n.is_read).length || 0;

  return (
    <>
      <div className="row between">
        <h1>Уведомления</h1>
        {unread > 0 && <button className="secondary" onClick={() => readAll.mutate()}>Прочитать все</button>}
      </div>
      <Loading query={q} />
      {q.data?.length === 0 && <p className="muted">Уведомлений нет.</p>}
      {q.data?.map((n) => (
        <div key={n.id} className={`card row between ${n.is_read ? "" : "unread"}`}>
          <div>
            <div>{n.text}</div>
            <div className="muted">{fmtDate(n.created_at)}</div>
          </div>
          {!n.is_read && <button className="secondary" onClick={() => read.mutate(n.id)}>Прочитано</button>}
        </div>
      ))}
    </>
  );
}
