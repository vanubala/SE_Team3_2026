import { useEffect, useState } from "react";
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  Grid,
  MenuItem,
  Stack,
  TextField,
  Typography,
  type SxProps,
  type Theme,
} from "@mui/material";
import {
  courierApi,
  type LockerDetails,
  type RegisterParcelInput,
} from "../../api/courierApi";
import type { SizeCategory } from "../../types/domain";

interface RegisterParcelDialogProps {
  open: boolean;
  submitting: boolean;
  error: string | null;
  stations?: LockerDetails[];
  onClose: () => void;
  onSubmit: (payload: RegisterParcelInput) => Promise<void>;
}

const SIZE_OPTIONS: { value: SizeCategory; label: string }[] = [
  { value: "SMALL", label: "Small — Envelopes & compact boxes" },
  { value: "MEDIUM", label: "Medium — Standard shoebox / apparel" },
  { value: "LARGE", label: "Large — Bulky parcels & equipment" },
];

function getDefaultExpectedDelivery(): string {
  const tomorrow = new Date(Date.now() + 24 * 60 * 60 * 1000);
  tomorrow.setMinutes(tomorrow.getMinutes() - tomorrow.getTimezoneOffset());
  return tomorrow.toISOString().slice(0, 16);
}

export function RegisterParcelDialog({
  open,
  submitting,
  error,
  stations: externalStations,
  onClose,
  onSubmit,
}: RegisterParcelDialogProps) {
  const [trackingNumber, setTrackingNumber] = useState("");
  const [sizeCategory, setSizeCategory] = useState<SizeCategory>("MEDIUM");
  const [recipientContact, setRecipientContact] = useState("");
  const [expectedDelivery, setExpectedDelivery] = useState(
    getDefaultExpectedDelivery
  );
  const [preferredLockerId, setPreferredLockerId] = useState("");
  const [notes, setNotes] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [fetchedStations, setFetchedStations] = useState<LockerDetails[]>([]);

  const stations = externalStations ?? fetchedStations;

  useEffect(() => {
    if (!open || externalStations) return;
    let cancelled = false;
    courierApi
      .listLockers()
      .then((list) => {
        if (!cancelled) setFetchedStations(list);
      })
      .catch(() => {
        // Keep "No preferred station" selectable if station lookup fails
      });
    return () => {
      cancelled = true;
    };
  }, [open, externalStations]);

  const resetForm = () => {
    setTrackingNumber("");
    setSizeCategory("MEDIUM");
    setRecipientContact("");
    setExpectedDelivery(getDefaultExpectedDelivery());
    setPreferredLockerId("");
    setNotes("");
    setLocalError(null);
  };

  useEffect(() => {
    if (open) {
      resetForm();
    }
  }, [open]);

  const handleClose = () => {
    if (submitting) return;
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }
    resetForm();
    onClose();
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);

    if (!trackingNumber.trim()) {
      setLocalError("Tracking barcode / external ID is required.");
      return;
    }
    if (!recipientContact.trim()) {
      setLocalError("Recipient email or phone number is required.");
      return;
    }
    if (!expectedDelivery) {
      setLocalError("Expected delivery date and time is required.");
      return;
    }

    await onSubmit({
      trackingNumber,
      sizeCategory,
      recipientContact,
      expectedDelivery,
      preferredLockerId: preferredLockerId || undefined,
      notes: notes || undefined,
    });
  };

  const lockerOptions = [
    { id: "", label: "No preferred station (choose during assignment)" },
    ...stations.map((s) => ({ id: s.lockerId, label: s.name })),
  ];

  const activeValue = lockerOptions.some((o) => o.id === preferredLockerId)
    ? preferredLockerId
    : "";

  return (
    <Dialog
      open={open}
      onClose={handleClose}
      maxWidth="md"
      fullWidth
      slotProps={{ transition: { unmountOnExit: true } }}
    >
      <DialogTitle sx={styles.dialogTitle}>Register Inbound Parcel</DialogTitle>

      <Box component="form" onSubmit={handleSubmit}>
        <DialogContent dividers sx={styles.dialogContent}>
          {(localError || error) && (
            <Alert severity="error" sx={styles.alert}>
              {localError || error}
            </Alert>
          )}

          <Grid container spacing={3}>
            <Grid size={{ xs: 12, md: 6 }}>
              <Typography variant="subtitle2" sx={styles.sectionHeading}>
                1. Shipment &amp; Recipient Details
              </Typography>
              <Divider sx={styles.sectionDivider} />

              <Stack spacing={2.25}>
                <TextField
                  required
                  fullWidth
                  label="Tracking Barcode / External ID"
                  placeholder="e.g., LU-2026-984512"
                  value={trackingNumber}
                  disabled={submitting}
                  onChange={(e) => setTrackingNumber(e.target.value)}
                  sx={styles.inputField}
                />

                <TextField
                  required
                  fullWidth
                  label="Recipient Contact (Email or Phone)"
                  placeholder="recipient@example.lu or +352621000111"
                  value={recipientContact}
                  disabled={submitting}
                  onChange={(e) => setRecipientContact(e.target.value)}
                  sx={styles.inputField}
                />

                <TextField
                  select
                  fullWidth
                  label="Preferred Destination Locker"
                  value={activeValue}
                  disabled={submitting}
                  onChange={(e) => setPreferredLockerId(e.target.value)}
                  sx={styles.inputField}
                >
                  {lockerOptions.map((item) => (
                    <MenuItem key={item.id || "none"} value={item.id}>
                      {item.label}
                    </MenuItem>
                  ))}
                </TextField>
              </Stack>
            </Grid>

            <Grid size={{ xs: 12, md: 6 }}>
              <Typography variant="subtitle2" sx={styles.sectionHeading}>
                2. Package Characteristics
              </Typography>
              <Divider sx={styles.sectionDivider} />

              <Stack spacing={2.25}>
                <TextField
                  select
                  required
                  fullWidth
                  label="Package Size Category"
                  value={sizeCategory}
                  disabled={submitting}
                  onChange={(e) =>
                    setSizeCategory(e.target.value as SizeCategory)
                  }
                  sx={styles.inputField}
                >
                  {SIZE_OPTIONS.map((opt) => (
                    <MenuItem key={opt.value} value={opt.value}>
                      {opt.label}
                    </MenuItem>
                  ))}
                </TextField>

                <TextField
                  required
                  fullWidth
                  type="datetime-local"
                  label="Expected Delivery Date & Time"
                  value={expectedDelivery}
                  disabled={submitting}
                  onChange={(e) => setExpectedDelivery(e.target.value)}
                  slotProps={{ inputLabel: { shrink: true } }}
                  sx={styles.inputField}
                />

                <TextField
                  fullWidth
                  multiline
                  rows={2}
                  label="Handling Instructions / Notes (Optional)"
                  placeholder="e.g., Fragile — keep upright"
                  value={notes}
                  disabled={submitting}
                  onChange={(e) => setNotes(e.target.value)}
                  sx={styles.inputField}
                />
              </Stack>
            </Grid>
          </Grid>
        </DialogContent>

        <DialogActions sx={styles.dialogActions}>
          <Button
            type="button"
            onClick={handleClose}
            disabled={submitting}
            sx={styles.cancelBtn}
          >
            Cancel
          </Button>
          <Button
            type="submit"
            variant="contained"
            disabled={submitting}
            sx={styles.submitBtn}
          >
            {submitting ? "Registering..." : "Register Parcel"}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}

const styles: Record<string, SxProps<Theme>> = {
  dialogTitle: {
    fontWeight: 800,
    color: "text.primary",
  },
  dialogContent: {
    bgcolor: "#F8FAFC",
    p: 3,
  },
  alert: {
    mb: 2.5,
    borderRadius: 2,
  },
  sectionHeading: {
    fontWeight: 800,
    color: "primary.main",
    textTransform: "uppercase",
    letterSpacing: 0.5,
  },
  sectionDivider: {
    mt: 0.75,
    mb: 2,
  },
  inputField: {
    bgcolor: "#FFFFFF",
  },
  dialogActions: {
    px: 3,
    py: 2,
  },
  cancelBtn: {
    color: "text.secondary",
    fontWeight: 700,
  },
  submitBtn: {
    bgcolor: "primary.main",
    fontWeight: 700,
    px: 3,
    borderRadius: 2,
    "&:hover": { bgcolor: "primary.dark" },
  },
};
