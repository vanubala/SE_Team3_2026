import { useEffect, useState } from "react";
import { Outlet } from "react-router-dom";
import {
  Alert,
  Box,
  Container,
  Link,
  Paper,
  Typography,
  type SxProps,
  type Theme,
} from "@mui/material";
import { terminalApi, type TerminalStation } from "../../api/terminalApi";
import { KioskHeader } from "./KioskHeader";

export interface TerminalOutletContext {
  lockerId: string;
  stations: TerminalStation[];
  setFeedback: (
    fb: { severity: "success" | "error" | "warning"; message: string } | null
  ) => void;
}

const FALLBACK_STATION: TerminalStation = {
  lockerId:
    import.meta.env.VITE_LOCKER_ID || "84a16ee9-4133-4b14-b5ee-8d9e2256d6aa",
  name: import.meta.env.VITE_LOCKER_NAME || "Maison du Savoir — Belval Campus",
  address: "2 Place de l'Université, 4365 Esch-sur-Alzette",
  openingHours: "24/7",
  operationalStatus: "ONLINE",
};

export function TerminalLayout() {
  const [stations, setStations] = useState<TerminalStation[]>([]);
  const [selectedLockerId, setSelectedLockerId] = useState<string>(
    FALLBACK_STATION.lockerId
  );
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
        setStations(list);
        setSelectedLockerId((prev) =>
          list.some((s) => s.lockerId === prev) ? prev : list[0].lockerId
        );
      })
      .catch(() => {
        // Keep fallback station if backend is unreachable
        if (!active) return;
        setStations([FALLBACK_STATION]);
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

  const activeStation =
    stations.find((s) => s.lockerId === selectedLockerId) ??
    stations[0] ??
    FALLBACK_STATION;

  const handleSelectLocker = (nextLockerId: string) => {
    setSelectedLockerId(nextLockerId);
    setFeedback(null);
  };

  return (
    <Box sx={styles.pageWrapper}>
      <Container maxWidth="md">
        <Paper elevation={2} sx={styles.kioskFrame}>
          <KioskHeader
            stationName={activeStation.name}
            stations={stations}
            selectedLockerId={activeStation.lockerId}
            onSelectLocker={handleSelectLocker}
          />

          <Box sx={styles.screenArea}>
            {feedback && (
              <Alert severity={feedback.severity} sx={styles.feedbackAlert}>
                {feedback.message}
              </Alert>
            )}

            <Outlet
              context={
                {
                  lockerId: activeStation.lockerId,
                  stations,
                  setFeedback,
                } satisfies TerminalOutletContext
              }
            />
          </Box>

          <Box sx={styles.footerBar}>
            <Typography variant="caption" sx={styles.footerText}>
              Need assistance with a compartment or pickup code?
            </Typography>
            <Link
              component="button"
              type="button"
              underline="hover"
              onClick={() => {}}
              sx={styles.supportLink}
            >
              Help &amp; Support
            </Link>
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
  footerBar: {
    px: { xs: 2.5, sm: 4 },
    py: 1.5,
    bgcolor: "#F8FAFC",
    borderTop: "1px solid",
    borderColor: "divider",
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    flexWrap: "wrap",
    gap: 1,
  },
  footerText: {
    color: "text.secondary",
  },
  supportLink: {
    fontSize: "0.8rem",
    fontWeight: 700,
    color: "primary.main",
    cursor: "pointer",
  },
};
