import { Box, Typography, type SxProps, type Theme } from "@mui/material";

interface KioskHeaderProps {
  stationName: string;
}

export function KioskHeader({ stationName }: KioskHeaderProps) {
  return (
    <Box sx={styles.headerBar}>
      <Box>
        <Typography variant="overline" sx={styles.brandLabel}>
          SMART PARCEL LOCKER TERMINAL
        </Typography>
        <Typography variant="subtitle1" sx={styles.stationName}>
          {stationName}
        </Typography>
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
  stationName: {
    fontWeight: 700,
    color: "text.primary",
    mt: 0.25,
  },
};
