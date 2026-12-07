import { useEffect, useState } from "react";
import { Outlet } from "react-router-dom";
import {
  Alert,
  Box,
  Container,
  Paper,
  type SxProps,
  type Theme,
} from "@mui/material";
import { terminalApi, type TerminalStation } from "../../api/terminalApi";
import { KioskHeader } from "./KioskHeader";

export interface TerminalOutletContext {
  lockerId: string;
  station: TerminalStation;
  setFeedback: (
    fb: { severity: "success" | "error" | "warning"; message: string } | null
  ) => void;
}

const FALLBACK_STATION: TerminalStation = {
  lockerId:
    import.meta.env.VITE_LOCKER_ID || "a3f29f83-9012-52e1-91bf-d7ee39675c03",
  name: import.meta.env.VITE_LOCKER_NAME || "Demo Belval Station",
  address: "2 Place de l'Université, 4365 Esch-sur-Alzette",
  openingHours: "24/7",
  operationalStatus: "ONLINE",
};

export function TerminalLayout() {
  const [station, setStation] = useState<TerminalStation>(FALLBACK_STATION);
  const [feedback, setFeedback] = useState<{
    severity: "success" | "error" | "warning";
    message: string;
  } | null>(null);

  useEffect(() => {
    let active = true;

    terminalApi
      .listLockers()
      .then((list) => {
        if (!active || list.length === 0) return;
        setStation(list[0]);
      })
      .catch(() => {
        if (!active) return;
        setStation(FALLBACK_STATION);
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!feedback || feedback.severity !== "success") return;

    const timer = window.setTimeout(() => {
      setFeedback(null);
    }, 4000);

    return () => window.clearTimeout(timer);
  }, [feedback]);

  return (
    <Box sx={styles.pageWrapper}>
      <Container maxWidth="md">
        <Paper elevation={2} sx={styles.kioskFrame}>
          <KioskHeader stationName={station.name} />

          <Box sx={styles.screenArea}>
            {feedback && (
              <Alert severity={feedback.severity} sx={styles.feedbackAlert}>
                {feedback.message}
              </Alert>
            )}

            <Outlet
              context={
                {
                  lockerId: station.lockerId,
                  station,
                  setFeedback,
                } satisfies TerminalOutletContext
              }
            />
          </Box>
        </Paper>
      </Container>
    </Box>
  );
}

const styles: Record<string, SxProps<Theme>> = {
  pageWrapper: {
    minHeight: "100vh",
    bgcolor: "#F8FAFC",
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    p: 2,
  },
  kioskFrame: {
    borderRadius: 4,
    overflow: "hidden",
    border: "1px solid #CBD5E1",
    boxShadow: "0 12px 32px rgba(15, 23, 42, 0.08)",
    bgcolor: "#FFFFFF",
  },
  screenArea: {
    p: { xs: 3, sm: 5 },
    minHeight: 430,
    display: "flex",
    flexDirection: "column",
    justifyContent: "center",
  },
  feedbackAlert: {
    mb: 3,
    borderRadius: 2,
  },
};
