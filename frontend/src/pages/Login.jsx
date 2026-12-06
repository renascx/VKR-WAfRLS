import { useState } from "react";
import { useAuth } from "../auth";
import { Notice } from "../components";

export default function Login() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ email: "", password: "", full_name: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "login") await login(form.email, form.password);
      else await register(form.email, form.password, form.full_name);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="center card">
      <h1>{mode === "login" ? "Вход" : "Регистрация"}</h1>
      <Notice error={error} />
      <form onSubmit={submit}>
        {mode === "register" && (
          <div className="field">
            <label>ФИО</label>
            <input required value={form.full_name} onChange={set("full_name")} />
          </div>
        )}
        <div className="field">
          <label>Email</label>
          <input type="email" required value={form.email} onChange={set("email")} />
        </div>
        <div className="field">
          <label>Пароль {mode === "register" && "(не короче 8 символов)"}</label>
          <input type="password" required minLength={mode === "register" ? 8 : 1}
                 value={form.password} onChange={set("password")} />
        </div>
        <button disabled={busy} style={{ width: "100%" }}>
          {mode === "login" ? "Войти" : "Зарегистрироваться"}
        </button>
      </form>
      <p className="muted" style={{ marginTop: "1rem" }}>
        {mode === "login" ? (
          <>
            Нет аккаунта?{" "}
            <a href="#" onClick={(e) => { e.preventDefault(); setMode("register"); setError(""); }}>Регистрация</a>
            <br />Забыли пароль? Обратитесь к администратору: он задаст новый.
          </>
        ) : (
          <>
            Уже есть аккаунт?{" "}
            <a href="#" onClick={(e) => { e.preventDefault(); setMode("login"); setError(""); }}>Войти</a>
          </>
        )}
      </p>
    </div>
  );
}
