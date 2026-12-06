import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Notice, roleName } from "../components";

export default function Profile() {
  const { user, setUser } = useAuth();
  const [name, setName] = useState(user.full_name);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [msg, setMsg] = useState({ ok: "", error: "" });

  async function save(e) {
    e.preventDefault();
    setMsg({ ok: "", error: "" });
    const body = { full_name: name };
    if (pw.new_password) Object.assign(body, pw);
    try {
      setUser(await api("/users/me", { method: "PATCH", body }));
      setPw({ current_password: "", new_password: "" });
      setMsg({ ok: "Профиль сохранён", error: "" });
    } catch (err) {
      setMsg({ ok: "", error: err.message });
    }
  }

  return (
    <>
      <h1>Профиль</h1>
      <form className="card" onSubmit={save} style={{ maxWidth: 480 }}>
        <Notice {...msg} />
        <p className="muted">{user.email} · {roleName[user.role]}</p>
        <div className="field">
          <label>ФИО</label>
          <input required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <h3>Смена пароля</h3>
        <div className="field">
          <label>Текущий пароль</label>
          <input type="password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
        </div>
        <div className="field">
          <label>Новый пароль (не короче 8 символов)</label>
          <input type="password" minLength={8} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
        </div>
        <button>Сохранить</button>
      </form>
    </>
  );
}
