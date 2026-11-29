import { useEffect, useState } from "react";
import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  Stack,
  Typography,
  type SxProps,
  type Theme,
} from "@mui/material";
import { courierApi, type LockerDetails } from "../../api/courierApi";
import type { Parcel } from "../../types/domain";
import { StatusBadge } from "../StatusBadge";

interface LockerInfoDialogProps {
  parcel: Parcel | null;
  onClose: () => void;
}

export function LockerInfoDialog({ parcel, onClose }: LockerInfoDialogProps) {
  const lockerId = parcel?.preferredLockerId ?? null;
  const [result, setResult] = useState<{
    lockerId: string;
    locker: LockerDetails | null;
    failed: boolean;
  } | null>(null);

  useEffect(() => {
    if (!lockerId) return;
    let cancelled = false;

    courierApi
      .getLockerDetails(lockerId)
      .then((details) => {
        if (!cancelled) setResult({ lockerId, locker: details, failed: false });
      })
      .catch(() => {
        if (!cancelled) setResult({ lockerId, locker: null, failed: true });
      });

    return () => {
      cancelled = true;
    };
  }, [lockerId]);

  // Only show the result that belongs to the locker of this parcel.
  const current = result?.lockerId === lockerId ? result : null;
  const locker = current?.locker ?? null;
  const loading = lockerId !== null && current === null;
  const offlineNote = current?.failed ?? false;

  if (!parcel) return null;

  return (
    <Dialog open={true} onClose={onClose} maxWidth="xs" fullWidth>
      <DialogTitle sx={styles.title}>
        Assigned Locker &amp; Drop-Off Info
      </DialogTitle>

      <DialogContent dividers sx={styles.content}>
        {loading ? (
          <Box sx={styles.loaderBox}>
            <CircularProgress size={26} />
          </Box>
        ) : (
          <Stack spacing={2}>
            {offlineNote && (
              <Alert severity="info" sx={styles.alert}>
                Showing cached station metadata while offline.
              </Alert>
            )}

            {/* Station Info Box */}
            <Box sx={styles.cardBox}>
              <Stack direction="row" sx={styles.stationHeader}>
                <Typography variant="subtitle1" sx={styles.stationName}>
                  {locker?.name ?? "Locker Station"}
                </Typography>
                {locker && <StatusBadge status={locker.operationalStatus} />}
              </Stack>

              <Typography variant="body2" sx={styles.detailRow}>
                <strong>Address:</strong> {locker?.address ?? "—"}
              </Typography>
              <Typography variant="body2" sx={styles.detailRow}>
                <strong>Opening Hours:</strong> {locker?.openingHours ?? "—"}
              </Typography>
            </Box>

            {/* Terminal Drop-Off Summary */}
            <Box sx={styles.dropoffBox}>
              <Typography variant="caption" sx={styles.dropoffLabel}>
                TERMINAL DROP-OFF CREDENTIALS
              </Typography>
              <Divider sx={styles.divider} />
              <Typography variant="body2" sx={styles.detailRow}>
                <strong>Parcel ID (enter at kiosk):</strong>{" "}
                <Box component="span" sx={styles.monoCode}>
                  {parcel.parcelId}
                </Box>
              </Typography>
              <Typography variant="body2" sx={styles.detailRow}>
                <strong>Reserved Door:</strong>{" "}
                {parcel.compartmentNumber
                  ? `Box #${parcel.compartmentNumber}`
                  : "Pending"}
              </Typography>
              <Typography variant="body2" sx={styles.detailRow}>
                <strong>Parcel Size:</strong> {parcel.sizeCategory}
              </Typography>
            </Box>
          </Stack>
        )}
      </DialogContent>

      <DialogActions sx={styles.actions}>
        <Button variant="contained" onClick={onClose} sx={styles.closeBtn}>
          Close
        </Button>
      </DialogActions>
    </Dialog>
  );
}

const styles: Record<string, SxProps<Theme>> = {
  title: {
    fontWeight: 800,
    color: "text.primary",
  },
  content: {
    bgcolor: "#F8FAFC",
    p: 3,
  },
  loaderBox: {
    py: 4,
    display: "flex",
    justifyContent: "center",
  },
  alert: {
    borderRadius: 2,
  },
  cardBox: {
    p: 2,
    borderRadius: 2,
    bgcolor: "#FFFFFF",
    border: "1px solid #E2E8F0",
  },
  stationHeader: {
    justifyContent: "space-between",
    alignItems: "flex-start",
    gap: 1,
    mb: 1,
  },
  stationName: {
    fontWeight: 800,
    color: "text.primary",
  },
  detailRow: {
    color: "text.secondary",
    mt: 0.5,
  },
  dropoffBox: {
    p: 2,
    borderRadius: 2,
    bgcolor: "#E3F2FD",
    border: "1px solid #BFDBFE",
  },
  dropoffLabel: {
    fontWeight: 800,
    color: "primary.main",
    letterSpacing: 0.6,
  },
  divider: {
    my: 1,
    borderColor: "#BFDBFE",
  },
  monoCode: {
    fontFamily: "monospace",
    fontWeight: 700,
    color: "text.primary",
  },
  actions: {
    px: 3,
    py: 2,
  },
  closeBtn: {
    bgcolor: "primary.main",
    fontWeight: 700,
    borderRadius: 2,
    "&:hover": { bgcolor: "primary.dark" },
  },
};
