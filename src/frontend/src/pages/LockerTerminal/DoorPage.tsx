import { useCallback, useEffect, useState } from "react";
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

// A pickup door screen left untouched this long is cancelled, so the PIN is
// not blocked until the 10-minute server expiry when the recipient walks away.
const PICKUP_IDLE_TIMEOUT_MS = 3 * 60 * 1000;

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

  const [activity, setActivity] = useState(0);

  const state =
    (location.state as DoorLocationState | null) ?? savedPickupState(lockerId);
  const pickupToken =
    state?.mode === "PICKUP" ? state.pickupSessionToken : undefined;

  const cancelPickup = useCallback(
    async (message: string) => {
      if (pickupToken) {
        try {
          await terminalApi.cancelPickup(pickupToken);
        } catch {
          // Unreachable server: the session still expires there on its own.
        }
      }
      pickupSessionStore.clear();
      setFeedback({ severity: "warning", message });
      navigate("/terminal", { replace: true });
    },
    [pickupToken, setFeedback, navigate]
  );

  useEffect(() => {
    if (!pickupToken) return;
    const timer = window.setTimeout(() => {
      void cancelPickup(
        "Pickup cancelled after inactivity. Enter your code again to collect your parcel."
      );
    }, PICKUP_IDLE_TIMEOUT_MS);
    return () => window.clearTimeout(timer);
  }, [pickupToken, activity, cancelPickup]);

  // Guard: if someone opens /terminal/door-open directly without unlocking a box first
  if (!state) {
    return <Navigate to="/terminal" replace />;
  }

  // The server no longer accepts this session (expired, cancelled, replaced):
  // drop it and start over, instead of offering buttons that cannot work.
  const endIfSessionGone = (err: unknown): boolean => {
    // A wrong PIN at retry is also a 401, but it carries remainingAttempts.
    if (
      !(err instanceof TerminalApiError) ||
      err.code !== "INVALID_CODE" ||
      err.remainingAttempts !== undefined
    ) {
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

  const handleRetryUnlock = async (pickupCode: string) => {
    if (loading || !state.pickupSessionToken) return;
    setActivity((n) => n + 1);
    setLoading(true);
    setFeedback(null);
    try {
      await terminalApi.retryPickupUnlock(state.pickupSessionToken, pickupCode);
      setFeedback({
        severity: "success",
        message: `Compartment #${state.compartmentNumber} unlocked again.`,
      });
    } catch (err) {
      if (endIfSessionGone(err)) return;
      const attempts =
        err instanceof TerminalApiError && err.remainingAttempts !== undefined
          ? ` (${err.remainingAttempts} attempts remaining)`
          : "";
      const msg =
        err instanceof TerminalApiError
          ? `${err.message}${attempts}`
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
      onRetryUnlock={pickupToken ? handleRetryUnlock : undefined}
      onCancel={
        pickupToken
          ? () => {
              if (loading) return;
              void cancelPickup(
                "Pickup cancelled. Your code can be used again."
              );
            }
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
