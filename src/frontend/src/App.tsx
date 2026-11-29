import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { LayoutShell } from "./components/LayoutShell";
import { ProtectedRoute } from "./components/ProtectedRoute";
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
          {/* Public Staff Login */}
          <Route path="/login" element={<LoginUI />} />

          {/* Public Kiosk Terminal (UC3 & UC4) */}
          <Route path="/terminal" element={<TerminalLayout />}>
            <Route index element={<TerminalHomePage />} />
            <Route path=":mode" element={<TerminalCodePage />} />
            <Route path="door-open" element={<TerminalDoorPage />} />
          </Route>

          {/* Protected Courier Portal (UC1 & UC2) */}
          <Route element={<ProtectedRoute allowedRole="COURIER" />}>
            <Route element={<LayoutShell />}>
              <Route path="/courier" element={<CourierDashboard />} />
            </Route>
          </Route>

          {/* Protected Administrator Portal (UC5) */}
          <Route element={<ProtectedRoute allowedRole="ADMIN" />}>
            <Route element={<LayoutShell />}>
              <Route path="/admin" element={<AdminDashboard />} />
            </Route>
          </Route>

          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
