import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { LayoutShell } from "./components/LayoutShell";
// import { ProtectedRoute } from "./components/ProtectedRoute";
import { TerminalLayout } from "./components/LockerTerminal/TerminalLayout";
import { AuthProvider } from "./context/AuthContext";
import { LoginUI } from "./pages/LoginUI";
import { TerminalCodePage } from "./pages/LockerTerminal/CodePage";
import { TerminalDoorPage } from "./pages/LockerTerminal/DoorPage";
import { TerminalHomePage } from "./pages/LockerTerminal/HomePage";
import { CourierDashboard } from "./pages/CourierDashboard";
import { AdminDashboard } from "./pages/AdminDashboard";

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          {/* Staff Login */}
          <Route path="/login" element={<LoginUI />} />

          {/* Kiosk Terminal (UC3 & UC4) */}
          <Route path="/terminal" element={<TerminalLayout />}>
            <Route index element={<TerminalHomePage />} />
            <Route path=":mode" element={<TerminalCodePage />} />
            <Route path="door-open" element={<TerminalDoorPage />} />
          </Route>

          {/* Dashboards (Temporarily unprotected for UI preview) */}
          <Route element={<LayoutShell />}>
            <Route path="/courier" element={<CourierDashboard />} />
            <Route path="/admin" element={<AdminDashboard />} />
          </Route>

          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
