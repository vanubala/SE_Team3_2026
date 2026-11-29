import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Box,
  Button,
  Stack,
  Typography,
  type SxProps,
  type Theme,
} from "@mui/material";
import {
  courierApi,
  type LockerDetails,
  type RegisterParcelInput,
} from "../api/courierApi";
import { AssignCompartmentDialog } from "../components/Courier/AssignCompartment";
import { CourierStatsRow } from "../components/Courier/CourierStats";
import { LockerInfoDialog } from "../components/Courier/LockerInfo";
import { ParcelListTable } from "../components/Courier/ParcelList";
import { RegisterParcelDialog } from "../components/Courier/RegisterForm";
import { useAuth } from "../context/useAuth";
import { ApiError, type Parcel } from "../types/domain";

export function CourierDashboard() {
  const { user } = useAuth();

  const [parcels, setParcels] = useState<Parcel[]>([]);
  const [stations, setStations] = useState<LockerDetails[]>([]);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState<{
    severity: "success" | "error";
    message: string;
  } | null>(null);

  // UC1 Registration dialog state
  const [registerOpen, setRegisterOpen] = useState(false);
  const [registerDialogKey, setRegisterDialogKey] = useState(0);
  const [registerSubmitting, setRegisterSubmitting] = useState(false);
  const [registerError, setRegisterError] = useState<string | null>(null);

  // UC2 Compartment Assignment & Locker Info dialog states
  const [parcelToAssign, setParcelToAssign] = useState<Parcel | null>(null);
  const [parcelForLockerInfo, setParcelForLockerInfo] = useState<Parcel | null>(
    null
  );

  const loadDashboardData = useCallback(
    () =>
      Promise.all([courierApi.listParcels(), courierApi.listLockers()])
        .then(([parcelList, lockerList]) => {
          setParcels(parcelList);
          setStations(lockerList);
        })
        .catch((err) => {
          const msg =
            err instanceof ApiError
              ? err.message
              : "Failed to load courier dashboard data.";
          setFeedback({ severity: "error", message: msg });
        })
        .finally(() => setLoading(false)),
    []
  );

  useEffect(() => {
    loadDashboardData();
  }, [loadDashboardData]);

  const stationNames = useMemo(
    () => Object.fromEntries(stations.map((s) => [s.lockerId, s.name])),
    [stations]
  );

  const handleRegisterParcel = async (input: RegisterParcelInput) => {
    setRegisterSubmitting(true);
    setRegisterError(null);
    try {
      const created = await courierApi.registerParcel(input);
      setRegisterOpen(false);
      setFeedback({
        severity: "success",
        message: `Parcel ${created.trackingNumber} registered (Terminal ID: ${created.parcelId}).`,
      });
      setLoading(true);
      await loadDashboardData();
    } catch (err) {
      setRegisterError(
        err instanceof ApiError ? err.message : "Unable to register parcel."
      );
    } finally {
      setRegisterSubmitting(false);
    }
  };

  const handleCompartmentAssigned = async (
    parcelId: string,
    compartmentNumber: number
  ) => {
    setParcelToAssign(null);
    setFeedback({
      severity: "success",
      message: `Parcel ${parcelId} assigned to Compartment #${compartmentNumber}. Ready for terminal drop-off.`,
    });
    setLoading(true);
    await loadDashboardData();
  };

  const filteredParcels =
    statusFilter === "ALL"
      ? parcels
      : parcels.filter((p) => p.status === statusFilter);

  return (
    <Box>
      <Stack direction={{ xs: "column", sm: "row" }} sx={styles.headerRow}>
        <Box>
          <Typography variant="h4" sx={styles.greeting}>
            Hi, {user?.name ?? "Courier"}
          </Typography>
        </Box>

        <Button
          variant="contained"
          size="large"
          onClick={() => {
            setRegisterError(null);
            setRegisterDialogKey((key) => key + 1);
            setRegisterOpen(true);
          }}
          sx={styles.registerCtaBtn}
        >
          + Register Parcel
        </Button>
      </Stack>

      {feedback && (
        <Alert
          severity={feedback.severity}
          onClose={() => setFeedback(null)}
          sx={styles.feedbackAlert}
        >
          {feedback.message}
        </Alert>
      )}

      <CourierStatsRow parcels={parcels} />

      <ParcelListTable
        parcels={filteredParcels}
        stationNames={stationNames}
        statusFilter={statusFilter}
        loading={loading}
        onFilterChange={setStatusFilter}
        onOpenAssign={setParcelToAssign}
        onViewLockerInfo={setParcelForLockerInfo}
      />

      <RegisterParcelDialog
        key={registerDialogKey}
        open={registerOpen}
        submitting={registerSubmitting}
        error={registerError}
        stations={stations}
        onClose={() => setRegisterOpen(false)}
        onSubmit={handleRegisterParcel}
      />

      <AssignCompartmentDialog
        parcel={parcelToAssign}
        stations={stations}
        onClose={() => setParcelToAssign(null)}
        onAssigned={handleCompartmentAssigned}
      />

      <LockerInfoDialog
        key={parcelForLockerInfo?.parcelId ?? "none"}
        parcel={parcelForLockerInfo}
        onClose={() => setParcelForLockerInfo(null)}
      />
    </Box>
  );
}

const styles: Record<string, SxProps<Theme>> = {
  headerRow: {
    justifyContent: "space-between",
    alignItems: { xs: "flex-start", sm: "center" },
    gap: 2,
    mb: 3.5,
  },
  greeting: {
    fontWeight: 800,
    color: "text.primary",
  },
  registerCtaBtn: {
    bgcolor: "primary.main",
    fontWeight: 700,
    px: 3,
    py: 1.25,
    borderRadius: 2,
    "&:hover": { bgcolor: "primary.dark" },
  },
  feedbackAlert: {
    mb: 3,
    borderRadius: 2,
  },
};
