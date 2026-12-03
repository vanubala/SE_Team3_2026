import { env } from "../config/env";
import {
  TerminalApiError,
  type DepositConfirmResponse,
  type DepositUnlockResponse,
  type PickupConfirmResponse,
  type PickupVerifyResponse,
} from "../types/terminal";

export interface TerminalStation {
  lockerId: string;
  name: string;
  address: string;
  openingHours: string;
  operationalStatus: "ONLINE" | "OFFLINE" | "MAINTENANCE";
}

function buildHeaders(extraHeaders?: Record<string, string>): HeadersInit {
  return {
    "Content-Type": "application/json",
    ...extraHeaders,
  };
}

async function handleResponse<T>(res: Response): Promise<T> {
  const data = await res.json().catch(() => ({}));

  if (!res.ok) {
    const msg =
      (typeof data.message === "string" && data.message) ||
      (typeof data.detail === "string" && data.detail) ||
      "Terminal operation failed.";

    if (res.status === 401) {
      throw new TerminalApiError(msg, "INVALID_CODE", {
        remainingAttempts: data.remainingAttempts,
      });
    }
    if (res.status === 423 || res.status === 429) {
      throw new TerminalApiError(msg, "LOCKED", {
        retryAfterSeconds: data.retryAfterSeconds ?? 900,
      });
    }
    if (res.status === 404) {
      throw new TerminalApiError(msg, "NOT_FOUND");
    }
    if (res.status === 409) {
      throw new TerminalApiError(msg, "CONFLICT", {
        retryAfterSeconds: data.retryAfterSeconds,
      });
    }
    throw new TerminalApiError(msg, "NETWORK");
  }

  return data as T;
}

async function getJson<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${env.apiUrl}${path}`, {
      method: "GET",
      headers: buildHeaders(),
    });
  } catch {
    throw new TerminalApiError("Unable to reach locker server.", "NETWORK");
  }
  return handleResponse<T>(res);
}

async function postJson<T>(
  path: string,
  body: Record<string, unknown>,
  extraHeaders?: Record<string, string>
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${env.apiUrl}${path}`, {
      method: "POST",
      headers: buildHeaders(extraHeaders),
      body: JSON.stringify(body),
    });
  } catch {
    throw new TerminalApiError("Unable to reach locker server.", "NETWORK");
  }
  return handleResponse<T>(res);
}

export const terminalApi = {
  // Fetch all stations for the terminal selector (no auth required)
  listLockers: () => getJson<TerminalStation[]>("/terminal/lockers"),

  // UC3: Courier Drop-Off
  unlockForDeposit: (lockerId: string, parcelId: string) =>
    postJson<DepositUnlockResponse>("/terminal/deposit/unlock", {
      lockerId,
      parcelId,
    }),

  confirmDeposit: (lockerId: string, parcelId: string, compartmentId: string) =>
    postJson<DepositConfirmResponse>(
      "/terminal/deposit/confirm",
      {
        parcelId,
        compartmentId,
        doorClosed: true,
        parcelDetected: true,
      },
      { "X-Locker-Id": lockerId }
    ),

  // UC4: Guest Recipient Pick-Up
  verifyPickupPin: (lockerId: string, pickupCode: string) =>
    postJson<PickupVerifyResponse>("/terminal/pickup/verify", {
      lockerId,
      pickupCode,
    }),

  // Reopen the door for the current pickup session (door did not open).
  // The PIN is required again, so an abandoned door screen cannot reopen it.
  retryPickupUnlock: (pickupSessionToken: string, pickupCode: string) =>
    postJson<PickupVerifyResponse>("/terminal/pickup/unlock", {
      pickupSessionToken,
      pickupCode,
    }),

  // End the current pickup session without collecting; the PIN works again.
  cancelPickup: (pickupSessionToken: string) =>
    postJson<void>("/terminal/pickup/cancel", { pickupSessionToken }),

  confirmPickup: (
    parcelId: string,
    compartmentId: string,
    pickupSessionToken: string
  ) =>
    postJson<PickupConfirmResponse>("/terminal/pickup/confirm", {
      parcelId,
      compartmentId,
      doorClosed: true,
      pickupSessionToken,
    }),
};
