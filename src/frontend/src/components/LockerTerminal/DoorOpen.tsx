import { useState } from "react";
import {
  Box,
  Button,
  Card,
  CardContent,
  Divider,
  Stack,
  TextField,
  Typography,
  type SxProps,
  type Theme,
} from "@mui/material";
import type { TerminalMode } from "../../types/terminal";

interface DoorOpenStepProps {
  mode: TerminalMode;
  compartmentNumber: number;
  parcelId: string;
  loading: boolean;
  onConfirmClose: () => void;
  /** Pickup only: resend the unlock for the current session; needs the PIN again. */
  onRetryUnlock?: (pickupCode: string) => void;
  /** Pickup only: end the session without collecting. */
  onCancel?: () => void;
}

export function DoorOpenStep({
  mode,
  compartmentNumber,
  parcelId,
  loading,
  onConfirmClose,
  onRetryUnlock,
  onCancel,
}: DoorOpenStepProps) {
  const isPickup = mode === "PICKUP";
  const [askPin, setAskPin] = useState(false);
  const [retryPin, setRetryPin] = useState("");

  const submitRetry = () => {
    if (!onRetryUnlock || retryPin.length !== 6) return;
    onRetryUnlock(retryPin);
    setRetryPin("");
    setAskPin(false);
  };

  return (
    <Box>
      <Typography variant="h5" sx={styles.heading}>
        {isPickup ? "Customer Pickup" : "Courier Deposit"}
      </Typography>

      <Divider sx={styles.divider} />

      <Stack
        direction={{ xs: "column", sm: "row" }}
        spacing={4}
        sx={styles.contentRow}
      >
        <Card elevation={3} sx={styles.lockerCard}>
          <Box sx={styles.lockerBanner}>
            <Typography variant="subtitle1" sx={styles.lockerLabel}>
              LOCKER
            </Typography>
          </Box>
          <CardContent sx={styles.lockerNumberBox}>
            <Typography variant="h1" sx={styles.lockerNumber}>
              {compartmentNumber}
            </Typography>
          </CardContent>
        </Card>

        <Box sx={styles.instructionColumn}>
          <Typography variant="h6" sx={styles.instructionText}>
            {isPickup
              ? "Please collect your parcel and remember to close the locker door."
              : `Place parcel ${parcelId} inside and remember to close the locker door.`}
          </Typography>

          <Button
            variant="contained"
            color="success"
            size="large"
            fullWidth
            disabled={loading}
            onClick={onConfirmClose}
            sx={styles.confirmButton}
          >
            {loading ? "Confirming..." : "Close Door"}
          </Button>

          {onRetryUnlock && !askPin && (
            <Button
              variant="text"
              size="small"
              fullWidth
              disabled={loading}
              onClick={() => setAskPin(true)}
              sx={styles.retryButton}
            >
              Door didn't open? Try again
            </Button>
          )}

          {onRetryUnlock && askPin && (
            <Box
              component="form"
              onSubmit={(e) => {
                e.preventDefault();
                submitRetry();
              }}
              sx={styles.retryForm}
            >
              <TextField
                fullWidth
                autoFocus
                size="small"
                label="Enter your PIN again"
                value={retryPin}
                disabled={loading}
                onChange={(e) =>
                  setRetryPin(e.target.value.replace(/\D/g, "").slice(0, 6))
                }
                slotProps={{
                  htmlInput: {
                    inputMode: "numeric",
                    style: { textAlign: "center", letterSpacing: "0.25em" },
                  },
                }}
              />
              <Button
                type="submit"
                variant="contained"
                size="small"
                fullWidth
                disabled={loading || retryPin.length !== 6}
                sx={styles.retryButton}
              >
                Unlock again
              </Button>
            </Box>
          )}

          {onCancel && (
            <Button
              variant="outlined"
              color="inherit"
              size="small"
              fullWidth
              disabled={loading}
              onClick={onCancel}
              sx={styles.retryButton}
            >
              Cancel pickup
            </Button>
          )}
        </Box>
      </Stack>
    </Box>
  );
}

const styles: Record<string, SxProps<Theme>> = {
  heading: {
    fontWeight: 700,
    textAlign: "center",
    color: "#334155",
    mb: 3,
  },
  divider: {
    mb: 4,
  },
  contentRow: {
    alignItems: "center",
    justifyContent: "center",
  },
  lockerCard: {
    width: 220,
    textAlign: "center",
    borderRadius: 2,
    overflow: "hidden",
    border: "1px solid #e2e8f0",
  },
  lockerBanner: {
    bgcolor: "primary.main",
    color: "#fff",
    py: 1,
  },
  lockerLabel: {
    fontWeight: 800,
    letterSpacing: 1.5,
  },
  lockerNumberBox: {
    py: 4,
    bgcolor: "#E3F2FD",
  },
  lockerNumber: {
    fontWeight: 800,
    color: "#0f172a",
  },
  instructionColumn: {
    maxWidth: 280,
    textAlign: { xs: "center", sm: "left" },
  },
  instructionText: {
    fontWeight: 600,
    color: "#1e293b",
    mb: 1,
  },
  confirmButton: {
    mt: 2,
    py: 1.5,
    fontWeight: 700,
    borderRadius: 2,
    textTransform: "none",
    color: "primary",
  },
  retryButton: {
    mt: 1,
    textTransform: "none",
  },
  retryForm: {
    mt: 2,
  },
};
