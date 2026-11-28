import { useEffect, useState } from "react";
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  MenuItem,
  Stack,
  TextField,
  Typography,
  type SxProps,
  type Theme,
} from "@mui/material";
import { courierApi, type LockerDetails } from "../../api/courierApi";
import { ApiError, type Compartment, type Parcel } from "../../types/domain";
import { LockerBankGrid } from "../LockerGrid";

interface AssignCompartmentDialogProps {
  parcel: Parcel | null;
  stations?: LockerDetails[];
  onClose: () => void;
  onAssigned: (parcelId: string, compartmentNumber: number) => void;
}

const SIZE_RANK: Record<Parcel["sizeCategory"], number> = {
  SMALL: 0,
  MEDIUM: 1,
  LARGE: 2,
};

export function AssignCompartmentDialog({
  parcel,
  stations: externalStations,
  onClose,
  onAssigned,
}: AssignCompartmentDialogProps) {
  const [fetchedStations, setFetchedStations] = useState<LockerDetails[]>([]);
  const [lockerId, setLockerId] = useState("");
  const [compartments, setCompartments] = useState<Compartment[]>([]);
  const [recommendedId, setRecommendedId] = useState<string | null>(null);
  const [selectedCompId, setSelectedCompId] = useState<string>("");
  const [loadingOptions, setLoadingOptions] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const stations = externalStations ?? fetchedStations;

  useEffect(() => {
    if (!parcel || externalStations) return;
    let cancelled = false;
    courierApi
      .listLockers()
      .then((list) => {
        if (!cancelled) setFetchedStations(list);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof ApiError
              ? err.message
              : "Unable to load locker stations."
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [parcel, externalStations]);

  useEffect(() => {
    if (!parcel || stations.length === 0) return;
    const preferred = parcel.preferredLockerId;
    const valid = preferred && stations.some((s) => s.lockerId === preferred);
    setLockerId(valid ? preferred : stations[0].lockerId);
  }, [parcel, stations]);

  const activeLockerId = stations.some((s) => s.lockerId === lockerId)
    ? lockerId
    : (stations[0]?.lockerId ?? "");

  useEffect(() => {
    if (!parcel || !activeLockerId) return;

    let cancelled = false;
    setLoadingOptions(true);
    setError(null);
    setCompartments([]);
    setSelectedCompId("");

    courierApi
      .getAvailableCompartments(activeLockerId, parcel.sizeCategory)
      .then((res) => {
        if (cancelled) return;
        setCompartments(res.availableCompartments);
        setRecommendedId(res.recommendedCompartmentId);
        setSelectedCompId(res.recommendedCompartmentId);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(
          err instanceof ApiError
            ? err.message
            : "Unable to load available compartments."
        );
      })
      .finally(() => {
        if (!cancelled) setLoadingOptions(false);
      });

    return () => {
      cancelled = true;
    };
  }, [parcel, activeLockerId]);

  const handleClose = () => {
    if (submitting) return;
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }
    onClose();
  };

  const handleConfirm = async () => {
    if (!parcel || !activeLockerId || !selectedCompId || submitting) return;
    setSubmitting(true);
    setError(null);

    try {
      const res = await courierApi.assignCompartment(
        parcel.parcelId,
        activeLockerId,
        selectedCompId
      );
      if (document.activeElement instanceof HTMLElement) {
        document.activeElement.blur();
      }
      onAssigned(res.parcelId, res.compartmentNumber);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to assign compartment."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog
      open={parcel !== null}
      onClose={handleClose}
      maxWidth="md"
      fullWidth
      slotProps={{ transition: { unmountOnExit: true } }}
    >
      <DialogTitle sx={styles.dialogTitle}>
        Assign Locker Compartment — {parcel?.trackingNumber}
      </DialogTitle>

      <DialogContent dividers sx={styles.dialogContent}>
        <Stack direction="row" spacing={1.5} sx={styles.parcelMetaRow}>
          <Chip
            size="small"
            label={`Parcel Size: ${parcel?.sizeCategory}`}
            sx={styles.metaChip}
          />
          {parcel?.recipientContact && (
            <Typography variant="caption" sx={styles.metaText}>
              Recipient: {parcel.recipientContact}
            </Typography>
          )}
        </Stack>

        <TextField
          select
          fullWidth
          label="Target Locker Station"
          value={activeLockerId}
          disabled={loadingOptions || submitting || stations.length === 0}
          onChange={(e) => setLockerId(e.target.value)}
          sx={styles.stationSelect}
        >
          {stations.map((st) => (
            <MenuItem key={st.lockerId} value={st.lockerId}>
              {st.name}
            </MenuItem>
          ))}
        </TextField>

        {error && (
          <Alert severity="error" sx={styles.alert}>
            {error}
          </Alert>
        )}

        {loadingOptions ? (
          <Box sx={styles.loaderBox}>
            <CircularProgress size={28} />
          </Box>
        ) : (
          compartments.length > 0 && (
            <Box>
              <Typography variant="subtitle2" sx={styles.gridLabel}>
                Click an available compartment door to reserve it:
              </Typography>

              <LockerBankGrid
                compartments={compartments}
                selectedCompartmentId={selectedCompId}
                recommendedCompartmentId={recommendedId}
                isSelectable={(comp) =>
                  parcel !== null &&
                  comp.status === "AVAILABLE" &&
                  SIZE_RANK[comp.sizeCategory] >= SIZE_RANK[parcel.sizeCategory]
                }
                onSelectCompartment={(comp) =>
                  setSelectedCompId(comp.compartmentId)
                }
              />
            </Box>
          )
        )}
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
          type="button"
          variant="contained"
          disabled={submitting || loadingOptions || !selectedCompId}
          onClick={handleConfirm}
          sx={styles.confirmBtn}
        >
          {submitting ? "Assigning..." : "Confirm Assignment"}
        </Button>
      </DialogActions>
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
  parcelMetaRow: {
    alignItems: "center",
    mb: 2.5,
  },
  metaChip: {
    bgcolor: "#E3F2FD",
    color: "primary.main",
    fontWeight: 700,
  },
  metaText: {
    color: "text.secondary",
  },
  stationSelect: {
    bgcolor: "#FFFFFF",
    mb: 2.5,
  },
  alert: {
    mb: 2,
    borderRadius: 2,
  },
  loaderBox: {
    py: 4,
    display: "flex",
    justifyContent: "center",
  },
  gridLabel: {
    fontWeight: 700,
    color: "text.primary",
    mb: 1,
  },
  dialogActions: {
    px: 3,
    py: 2,
  },
  cancelBtn: {
    color: "text.secondary",
    fontWeight: 700,
  },
  confirmBtn: {
    bgcolor: "primary.main",
    fontWeight: 700,
    px: 3,
    borderRadius: 2,
    "&:hover": { bgcolor: "primary.dark" },
  },
};