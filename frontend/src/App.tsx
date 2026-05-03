import type { ReactElement } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./context/AuthContext";
import AdminPage from "./pages/AdminPage";
import BootstrapPage from "./pages/BootstrapPage";
import ChatPage from "./pages/ChatPage";
import LoginPage from "./pages/LoginPage";

function Private({ children }: { children: ReactElement }) {
  const { token, loading } = useAuth();
  if (loading) return <div className="muted center">Signing in…</div>;
  if (!token) return <Navigate to="/login" replace />;
  return children;
}

function AdminOnly({ children }: { children: ReactElement }) {
  const { user } = useAuth();
  if (user?.role !== "admin") return <Navigate to="/chat" replace />;
  return children;
}

export default function App() {
  return (
    <Routes>
      <Route path="/bootstrap" element={<BootstrapPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/chat"
        element={
          <Private>
            <ChatPage />
          </Private>
        }
      />
      <Route
        path="/admin"
        element={
          <Private>
            <AdminOnly>
              <AdminPage />
            </AdminOnly>
          </Private>
        }
      />
      <Route path="/" element={<Navigate to="/chat" replace />} />
      <Route path="*" element={<Navigate to="/chat" replace />} />
    </Routes>
  );
}
