import { Navigate, NavLink, Route, Routes } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { useAuth } from "./auth";
import { roleName } from "./components";
import Login from "./pages/Login";
import Courses from "./pages/Courses";
import Course from "./pages/Course";
import Assignment from "./pages/Assignment";
import TestPage from "./pages/TestPage";
import Progress from "./pages/Progress";
import Notifications from "./pages/Notifications";
import Profile from "./pages/Profile";
import Admin from "./pages/Admin";

/** Защита экранов, без входа на /login*/
function Protected({ roles, children }) {
  const { user, loading } = useAuth();
  if (loading) return <p className="container muted">Загрузка…</p>;
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/courses" replace />;
  return children;
}

function Layout({ children }) {
  const { user, logout } = useAuth();
  const unread = useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () => api("/notifications?unread_only=true"),
    refetchInterval: 60000,
  });
  const count = unread.data?.length || 0;
  const link = ({ isActive }) => (isActive ? "active" : undefined);
  return (
    <>
      <nav className="nav">
        <span className="brand">Удалённое обучение</span>
        <NavLink to="/courses" className={link}>Курсы</NavLink>
        {user.role === "student" && <NavLink to="/progress" className={link}>Успеваемость</NavLink>}
        {user.role === "admin" && <NavLink to="/admin" className={link}>Администрирование</NavLink>}
        <NavLink to="/notifications" className={link}>
          Уведомления{count > 0 && <span className="badge">{count}</span>}
        </NavLink>
        <NavLink to="/profile" className={link}>{user.full_name} ({roleName[user.role]})</NavLink>
        <a href="#" onClick={(e) => { e.preventDefault(); logout(); }}>Выйти</a>
      </nav>
      <main className="container">{children}</main>
    </>
  );
}

const page = (el, roles) => (
  <Protected roles={roles}>
    <Layout>{el}</Layout>
  </Protected>
);

export default function App() {
  const { user } = useAuth();
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/courses" replace /> : <Login />} />
      <Route path="/courses" element={page(<Courses />)} />
      <Route path="/courses/:id" element={page(<Course />)} />
      <Route path="/assignments/:id" element={page(<Assignment />)} />
      <Route path="/tests/:id" element={page(<TestPage />)} />
      <Route path="/progress" element={page(<Progress />, ["student"])} />
      <Route path="/notifications" element={page(<Notifications />)} />
      <Route path="/profile" element={page(<Profile />)} />
      <Route path="/admin" element={page(<Admin />, ["admin"])} />
      <Route path="*" element={<Navigate to="/courses" replace />} />
    </Routes>
  );
}
