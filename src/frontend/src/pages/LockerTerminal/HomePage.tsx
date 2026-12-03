import { useEffect } from "react";
import { useNavigate, useOutletContext } from "react-router-dom";
import { pickupSessionStore } from "../../api/pickupSessionStore";
import { ActionSelectStep } from "../../components/LockerTerminal/ActionSelect";
import type { TerminalOutletContext } from "../../components/LockerTerminal/TerminalLayout";
import type { TerminalMode } from "../../types/terminal";

export function TerminalHomePage() {
  const navigate = useNavigate();
  const { lockerId, setFeedback } = useOutletContext<TerminalOutletContext>();

  // A pickup was interrupted (reload, crash): go back to its door screen.
  useEffect(() => {
    const saved = pickupSessionStore.load(lockerId);
    if (!saved) return;
    navigate("/terminal/door-open", {
      replace: true,
      state: {
        mode: "PICKUP",
        parcelId: saved.parcelId,
        compartmentId: saved.compartmentId,
        compartmentNumber: saved.compartmentNumber,
        pickupSessionToken: saved.pickupSessionToken,
      },
    });
  }, [lockerId, navigate]);

  const handleSelectMode = (mode: TerminalMode) => {
    setFeedback(null);
    navigate(mode === "PICKUP" ? "/terminal/pickup" : "/terminal/deposit");
  };

  return <ActionSelectStep onSelectMode={handleSelectMode} />;
}
