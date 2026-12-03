import { useState } from "react";
import {
  Navigate,
  useLocation,
  useNavigate,
  useOutletContext,
} from "react-router-dom";
import { pickupSessionStore } from "../../api/pickupSessionStore";
import { terminalApi } from "../../api/terminalApi";
import { DoorOpenStep } from "../../components/LockerTerminal/DoorOpen";
import type { TerminalOutletContext } from "../../components/LockerTerminal/TerminalLayout";
import { TerminalApiError, type TerminalMode } from "../../types/terminal";

interface DoorLocationState {
  mode: TerminalMode;
  parcelId: string;
  compartmentNumber: number;
  compartmentId?: string;
  pickupSessionToken?: string;
}

export function TerminalDoorPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const { lockerId, setFeedback } = useOutletContext<TerminalOutletContext>();
  const [loading, setLoading] = useState(false);

  const state =
    (location.state as DoorLocationState | null) ?? savedPickupState(lockerId);

  // Guard: if someone opens /terminal/door-open directly without unlocking a box first
  if (!state) {
    return <Navigate to="/terminal" replace />;
  }

  // The server no longer accepts this session (expired, cancelled, replaced):
  // drop it and start over, instead of offering buttons that cannot work.
  const endIfSessionGone = (err: unknown): boolean => {
    if (!(err instanceof TerminalApiError) || err.code !== "INVALID_CODE") {
      return false;
    }
    pickupSessionStore.clear();
    setFeedback({
      severity: "error",
      message: "This pickup session has ended. Please enter your code again.",
    });
    navigate("/terminal", { replace: true });
    return true;
  };

  const handleRetryUnlock = async () => {
    if (loading || !state.pickupSessionToken) return;
    setLoading(true);
    setFeedback(null);
    try {
      await terminalApi.retryPickupUnlock(state.pickupSessionToken);
      setFeedback({
        severity: "success",
        message: `Compartment #${state.compartmentNumber} unlocked again.`,
      });
    } catch (err) {
      if (endIfSessionGone(err)) return;
      const msg =
        err instanceof TerminalApiError
          ? err.message
          : "Failed to unlock the compartment.";
      setFeedback({ severity: "error", message: msg });
    } finally {
      setLoading(false);
    }
  };

  const handleConfirmClose = async () => {
    if (loading) return;
    setLoading(true);
    setFeedback(null);

    try {
      if (state.mode === "PICKUP") {
        if (!state.compartmentId || !state.pickupSessionToken) {
          throw new TerminalApiError(
            "Pickup session missing. Please enter your code again.",
            "INVALID_CODE"
          );
        }
        await terminalApi.confirmPickup(
          state.parcelId,
          state.compartmentId,
          state.pickupSessionToken
        );
        pickupSessionStore.clear();
        setFeedback({
          severity: "success",
          message: `Compartment #${state.compartmentNumber} closed. Parcel collected—thank you!`,
        });
      } else {
        if (!state.compartmentId) {
          throw new TerminalApiError(
            "Deposit session missing. Please enter the Parcel ID again.",
            "CONFLICT"
          );
        }
        await terminalApi.confirmDeposit(
          lockerId,
          state.parcelId,
          state.compartmentId
        );
        setFeedback({
          severity: "success",
          message: `Compartment #${state.compartmentNumber} closed. Parcel deposited & recipient notified!`,
        });
      }
      navigate("/terminal", { replace: true });
    } catch (err) {
      if (state.mode === "PICKUP" && endIfSessionGone(err)) return;
      const msg =
        err instanceof TerminalApiError
          ? err.message
          : "Failed to confirm door closure.";
      setFeedback({ severity: "error", message: msg });
    } finally {
      setLoading(false);
    }
  };

  return (
    <DoorOpenStep
      mode={state.mode}
      compartmentNumber={state.compartmentNumber}
      parcelId={state.parcelId}
      loading={loading}
      onConfirmClose={handleConfirmClose}
      onRetryUnlock={
        state.mode === "PICKUP" && state.pickupSessionToken
          ? handleRetryUnlock
          : undefined
      }
    />
  );
}

function savedPickupState(lockerId: string): DoorLocationState | null {
  const saved = pickupSessionStore.load(lockerId);
  if (!saved) return null;
  return {
    mode: "PICKUP",
    parcelId: saved.parcelId,
    compartmentId: saved.compartmentId,
    compartmentNumber: saved.compartmentNumber,
    pickupSessionToken: saved.pickupSessionToken,
  };
}
