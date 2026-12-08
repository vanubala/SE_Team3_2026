/**
 * Keeps the current pickup session on the terminal, so a reload or a kiosk
 * restart in the middle of a pickup resumes it instead of leaving the PIN
 * blocked ("already in progress") until the session expires on the server.
 *
 * localStorage, not sessionStorage: sessionStorage does not survive a browser
 * restart. The entry is cleared on confirm, cancel, or when the server no
 * longer accepts the session.
 */
const KEY = "terminal.pickupSession";
// Matches PICKUP_SESSION_TTL on the server.
const SESSION_TTL_MS = 10 * 60 * 1000;

export interface SavedPickupSession {
  lockerId: string;
  parcelId: string;
  compartmentId: string;
  compartmentNumber: number;
  pickupSessionToken: string;
  expiresAt: number;
}

export const pickupSessionStore = {
  save(session: Omit<SavedPickupSession, "expiresAt">): void {
    const saved: SavedPickupSession = {
      ...session,
      expiresAt: Date.now() + SESSION_TTL_MS,
    };
    localStorage.setItem(KEY, JSON.stringify(saved));
  },

  /** The saved session for this station, if it has not expired. */
  load(lockerId: string): SavedPickupSession | null {
    if (!lockerId) return null;
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    try {
      const saved = JSON.parse(raw) as SavedPickupSession;
      if (saved.expiresAt <= Date.now()) {
        localStorage.removeItem(KEY);
        return null;
      }
      return saved.lockerId === lockerId ? saved : null;
    } catch {
      localStorage.removeItem(KEY);
      return null;
    }
  },

  clear(): void {
    localStorage.removeItem(KEY);
  },
};
