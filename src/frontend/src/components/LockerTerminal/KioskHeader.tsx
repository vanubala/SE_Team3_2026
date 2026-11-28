import { useState } from "react";
import {
  Box,
  MenuItem,
  Select,
  Stack,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
  type SelectChangeEvent,
  type SxProps,
  type Theme,
} from "@mui/material";
import type { TerminalStation } from "../../api/terminalApi";

export type KioskLanguage = "FR" | "EN" | "DE" | "LU";

interface KioskHeaderProps {
  stationName: string;
  stations?: TerminalStation[];
  selectedLockerId?: string;
  onSelectLocker?: (lockerId: string) => void;
}

const LANGUAGES: KioskLanguage[] = ["FR", "EN", "DE", "LU"];

export function KioskHeader({
  stationName,
  stations = [],
  selectedLockerId = "",
  onSelectLocker,
}: KioskHeaderProps) {
  const [lang, setLang] = useState<KioskLanguage>("EN");

  const canSwitchStation =
    stations.length > 1 && typeof onSelectLocker === "function";

  const activeStationId = stations.some((s) => s.lockerId === selectedLockerId)
    ? selectedLockerId
    : stations[0]?.lockerId ?? "";

  const handleStationChange = (event: SelectChangeEvent<string>) => {
    onSelectLocker?.(event.target.value);
  };

  return (
    <Box sx={styles.headerBar}>
      <Box>
        <Typography variant="overline" sx={styles.brandLabel}>
          SMART LOCKER TERMINAL
        </Typography>

        {canSwitchStation ? (
          <Select
            size="small"
            variant="standard"
            disableUnderline
            value={activeStationId}
            onChange={handleStationChange}
            aria-label="Locker station selector"
            sx={styles.stationSelect}
          >
            {stations.map((station) => (
              <MenuItem key={station.lockerId} value={station.lockerId}>
                {station.name}
              </MenuItem>
            ))}
          </Select>
        ) : (
          <Typography variant="subtitle1" sx={styles.stationName}>
            {stationName}
          </Typography>
        )}
      </Box>

      <Stack direction="row" spacing={1.5} sx={styles.rightControls}>
        <ToggleButtonGroup
          size="small"
          exclusive
          value={lang}
          onChange={(_, nextLang: KioskLanguage | null) => {
            if (nextLang) setLang(nextLang);
          }}
          aria-label="Language selector"
          sx={styles.langGroup}
        >
          {LANGUAGES.map((code) => (
            <ToggleButton key={code} value={code} sx={styles.langButton}>
              {code}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
      </Stack>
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
  stationName: {
    fontWeight: 700,
    color: "text.primary",
  },
  stationSelect: {
    fontWeight: 700,
    fontSize: "1rem",
    color: "text.primary",
    "& .MuiSelect-select": {
      py: 0.25,
      pr: 3,
    },
  },
  rightControls: {
    alignItems: "center",
  },
  langGroup: {
    bgcolor: "#F8FAFC",
    borderRadius: 2,
  },
  langButton: {
    px: 1.25,
    py: 0.4,
    fontSize: "0.75rem",
    fontWeight: 700,
    color: "text.secondary",
    borderColor: "#E2E8F0",
    "&.Mui-selected": {
      bgcolor: "primary.main",
      color: "#FFFFFF",
      "&:hover": {
        bgcolor: "primary.dark",
      },
    },
  },
};
