export const env = {
    apiUrl: import.meta.env.VITE_API_URL || "http://localhost:3000/api",
    lockerId:
      import.meta.env.VITE_LOCKER_ID ||
      "84a16ee9-4133-4b14-b5ee-8d9e2256d6aa",
    terminalToken: (import.meta.env.VITE_TERMINAL_TOKEN as string | undefined) || "",
  } as const;