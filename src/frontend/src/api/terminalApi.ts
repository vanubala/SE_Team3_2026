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

function getTerminalToken(): string | undefined {
  const raw = (import.meta as { env?: Record<string, string | undefined> }).env
    ?.VITE_TERMINAL_TOKEN;
  return raw && raw.trim().length > 0 ? raw.trim() : undefined;
}

function buildHeaders(
  lockerId?: string,
  extraHeaders?: Record<string, string>
): HeadersInit {
  const token = getTerminalToken();
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(lockerId ? { "X-Locker-Id": lockerId } : {}),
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

async function getJson<T>(path: string, lockerId?: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${env.apiUrl}${path}`, {
      method: "GET",
      headers: buildHeaders(lockerId),
    });
  } catch {
    throw new TerminalApiError("Unable to reach locker server.", "NETWORK");
  }
  return handleResponse<T>(res);
}

async function postJson<T>(
  path: string,
  body: Record<string, unknown>,
  lockerId?: string,
  extraHeaders?: Record<string, string>
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${env.apiUrl}${path}`, {
      method: "POST",
      headers: buildHeaders(lockerId, extraHeaders),
      body: JSON.stringify(body),
    });
  } catch {
    throw new TerminalApiError("Unable to reach locker server.", "NETWORK");
  }
  return handleResponse<T>(res);
}

export const terminalApi = {
  // Fetch station(s) visible to this terminal
  listLockers: (lockerId?: string) =>
    getJson<TerminalStation[]>("/terminal/lockers", lockerId),

  // UC3: Courier Drop-Off
  unlockForDeposit: (lockerId: string, parcelId: string) =>
    postJson<DepositUnlockResponse>(
      "/terminal/deposit/unlock",
      { lockerId, parcelId },
      lockerId
    ),

  confirmDeposit: (lockerId: string, parcelId: string, compartmentId: string) =>
    postJson<DepositConfirmResponse>(
      "/terminal/deposit/confirm",
      {
        parcelId,
        compartmentId,
        doorClosed: true,
        parcelDetected: true,
      },
      lockerId
    ),

  // UC4: Guest Recipient Pick-Up
  verifyPickupPin: (lockerId: string, pickupCode: string) =>
    postJson<PickupVerifyResponse>(
      "/terminal/pickup/verify",
      { lockerId, pickupCode },
      lockerId
    ),

  retryPickupUnlock: (
    lockerId: string,
    pickupSessionToken: string,
    pickupCode: string
  ) =>
    postJson<PickupVerifyResponse>(
      "/terminal/pickup/unlock",
      { pickupSessionToken, pickupCode },
      lockerId
    ),

  cancelPickup: (lockerId: string, pickupSessionToken: string) =>
    postJson<void>("/terminal/pickup/cancel", { pickupSessionToken }, lockerId),

  confirmPickup: (
    lockerId: string,
    parcelId: string,
    compartmentId: string,
    pickupSessionToken: string,
    parcelDetected = false
  ) =>
    postJson<PickupConfirmResponse>(
      "/terminal/pickup/confirm",
      {
        parcelId,
        compartmentId,
        doorClosed: true,
        parcelDetected,
        pickupSessionToken,
      },
      lockerId
    ),
};
