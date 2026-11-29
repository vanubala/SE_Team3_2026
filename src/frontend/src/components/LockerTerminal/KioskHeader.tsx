import { useEffect, useState } from "react";
import {
  Box,
  MenuItem,
  Select,
  Typography,
  type SelectChangeEvent,
  type SxProps,
  type Theme,
} from "@mui/material";
import { terminalApi, type TerminalStation } from "../../api/terminalApi";

interface KioskHeaderProps {
  stationName?: string;
  stations?: TerminalStation[];
  selectedLockerId?: string;
  onSelectLocker?: (lockerId: string) => void;
}

export function KioskHeader({
  stationName,
  stations: externalStations,
  selectedLockerId = "",
  onSelectLocker,
}: KioskHeaderProps) {
  const [fetchedStations, setFetchedStations] = useState<TerminalStation[]>([]);
  const [internalLockerId, setInternalLockerId] = useState<string>("");

  const stations =
    externalStations && externalStations.length > 0
      ? externalStations
      : fetchedStations;

  useEffect(() => {
    if (externalStations && externalStations.length > 0) return;

    let active = true;
    terminalApi
      .listLockers()
      .then((list) => {
        if (!active || list.length === 0) return;
        setFetchedStations(list);
        const initialId = list.some((s) => s.lockerId === selectedLockerId)
          ? selectedLockerId
          : list[0].lockerId;
        setInternalLockerId(initialId);
        if (!selectedLockerId && onSelectLocker) {
          onSelectLocker(initialId);
        }
      })
      .catch(() => {
        // Leave stations empty if backend is unreachable
      });

    return () => {
      active = false;
    };
  }, [externalStations, selectedLockerId, onSelectLocker]);

  const currentId = selectedLockerId || internalLockerId;
  const activeStationId = stations.some((s) => s.lockerId === currentId)
    ? currentId
    : (stations[0]?.lockerId ?? "");

  const handleStationChange = (event: SelectChangeEvent<string>) => {
    const nextId = event.target.value;
    setInternalLockerId(nextId);
    onSelectLocker?.(nextId);
  };

  return (
    <Box sx={styles.headerBar}>
      <Box>
        <Typography variant="overline" sx={styles.brandLabel}>
          SMART LOCKER TERMINAL
        </Typography>

        <Select
          size="small"
          displayEmpty
          value={activeStationId}
          disabled={stations.length === 0}
          onChange={handleStationChange}
          aria-label="Locker station selector"
          sx={styles.stationSelect}
        >
          {stations.length === 0 ? (
            <MenuItem value="" disabled>
              {stationName || "Loading stations..."}
            </MenuItem>
          ) : (
            stations.map((station) => (
              <MenuItem key={station.lockerId} value={station.lockerId}>
                {station.name}
              </MenuItem>
            ))
          )}
        </Select>
      </Box>
    </Box>
  );
}

const styles: Record<string, SxProps<Theme>> = {
  headerBar: {
    bgcolor: "#FFFFFF",
    px: { xs: 2.5, sm: 4 },
    py: 2,
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    flexWrap: "wrap",
    gap: 1.5,
    borderBottom: "1px solid",
    borderColor: "divider",
  },
  brandLabel: {
    display: "block",
    lineHeight: 1.2,
    fontWeight: 800,
    color: "primary.main",
    letterSpacing: 1,
  },
  stationSelect: {
    mt: 0.5,
    minWidth: 240,
    fontWeight: 700,
    fontSize: "0.95rem",
    color: "text.primary",
    bgcolor: "#F8FAFC",
    borderRadius: 1.5,
    "& .MuiSelect-select": {
      py: 0.75,
      px: 1.5,
    },
  },
};