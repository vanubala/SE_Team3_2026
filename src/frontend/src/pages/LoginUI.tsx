import { useState, type SubmitEvent } from "react";
import { Link as RouterLink, Navigate, useNavigate } from "react-router-dom";
import {
  Box,
  Button,
  Card,
  CardContent,
  Container,
  Divider,
  Link,
  Popover,
  Stack,
  Typography,
  type SxProps,
  type Theme,
} from "@mui/material";
import { LoginForm } from "../components/Auth/LoginForm";
import { useAuth } from "../context/useAuth";
import { ApiError } from "../types/domain";

const DEMO_ACCOUNTS = [
  {
    roleLabel: "Courier",
    email: "courier@example.test",
    password: import.meta.env.VITE_DEMO_COURIER_PASSWORD || "",
  },
  {
    roleLabel: "Admin",
    email: "admin@example.test",
    password: import.meta.env.VITE_DEMO_ADMIN_PASSWORD || "",
  },
];

export function LoginUI() {
  const { user, isAuthenticated, login } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null);

  if (isAuthenticated && user) {
    return (
      <Navigate to={user.role === "ADMIN" ? "/admin" : "/courier"} replace />
    );
  }

  const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!email.trim() || !password || loading) return;

    setLoading(true);
    setError(null);

    try {
      const authenticatedUser = await login(email, password);
      navigate(authenticatedUser.role === "ADMIN" ? "/admin" : "/courier", {
        replace: true,
      });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Unable to sign in. Please try again.");
      }
    } finally {
      setLoading(false);
    }
  };

  const handleFillAccount = (demoEmail: string, demoPassword: string) => {
    setEmail(demoEmail);
    if (demoPassword) {
      setPassword(demoPassword);
    }
    setError(null);
    setAnchorEl(null);
  };

  return (
    <Box sx={styles.pageWrapper}>
      <Container maxWidth="xs">
        <Card elevation={2} sx={styles.loginCard}>
          <Box sx={styles.topAccentBar} />

          <CardContent sx={styles.cardBody}>
            <Stack spacing={0.5} sx={styles.headerBlock}>
              <Box sx={styles.logoBadge}>Smart Parcel Locker</Box>
              <Typography variant="h5" sx={styles.title}>
                Login Portal
              </Typography>
              <Typography variant="body2" sx={styles.subtitle}>
                Sign in as a Courier or System Administrator
              </Typography>
            </Stack>

            <LoginForm
              email={email}
              password={password}
              loading={loading}
              error={error}
              onEmailChange={setEmail}
              onPasswordChange={setPassword}
              onSubmit={handleSubmit}
            />

            <Divider sx={styles.divider} />

            <Box sx={styles.footerRow}>
              <Link
                component="button"
                type="button"
                underline="hover"
                onClick={(e) => setAnchorEl(e.currentTarget)}
                sx={styles.helperTrigger}
              >
                Forgot your password ?
              </Link>

              <Typography variant="caption" sx={styles.footerText}>
                {" "}
                -{" "}
              </Typography>

              <Link
                component={RouterLink}
                to="/terminal"
                underline="hover"
                sx={styles.kioskLink}
              >
                Open Kiosk Terminal
              </Link>
            </Box>

            <Popover
              open={Boolean(anchorEl)}
              anchorEl={anchorEl}
              onClose={() => setAnchorEl(null)}
              anchorOrigin={{ vertical: "top", horizontal: "center" }}
              transformOrigin={{ vertical: "bottom", horizontal: "center" }}
              slotProps={{ paper: { sx: styles.popoverPaper } }}
            >
              <Typography variant="caption" sx={styles.popoverTitle}>
                Demo Test Accounts
              </Typography>
              <Stack spacing={1}>
                {DEMO_ACCOUNTS.map((acc) => (
                  <Box key={acc.email} sx={styles.accountRow}>
                    <Box>
                      <Typography variant="caption" sx={styles.accountRole}>
                        {acc.roleLabel}
                      </Typography>
                      <Typography variant="caption" sx={styles.accountEmail}>
                        {acc.email}
                      </Typography>
                    </Box>
                    <Button
                      size="small"
                      variant="outlined"
                      onClick={() => handleFillAccount(acc.email, acc.password)}
                      sx={styles.fillButton}
                    >
                      Fill
                    </Button>
                  </Box>
                ))}
              </Stack>
            </Popover>
          </CardContent>
        </Card>
      </Container>
    </Box>
  );
}

const styles: Record<string, SxProps<Theme>> = {
  pageWrapper: {
    minHeight: "100vh",
    bgcolor: "#F8FAFC",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    p: 2,
  },
  loginCard: {
    borderRadius: 3,
    overflow: "hidden",
    border: "1px solid #CBD5E1",
    boxShadow: "0 10px 28px rgba(15, 23, 42, 0.06)",
    bgcolor: "#FFFFFF",
  },
  topAccentBar: {
    height: 6,
    bgcolor: "primary.main",
  },
  cardBody: {
    p: { xs: 3, sm: 4 },
  },
  headerBlock: {
    alignItems: "center",
    textAlign: "center",
    mb: 3,
  },
  logoBadge: {
    bgcolor: "primary.main",
    color: "#FFFFFF",
    fontWeight: 800,
    fontSize: "0.85rem",
    letterSpacing: 1.2,
    px: 1.5,
    py: 0.5,
    borderRadius: 1.5,
    mb: 1,
  },
  title: {
    fontWeight: 800,
    color: "text.primary",
  },
  subtitle: {
    color: "text.secondary",
  },
  divider: {
    my: 2.5,
  },
  footerRow: {
    textAlign: "center",
  },
  footerText: {
    color: "text.secondary",
  },
  helperTrigger: {
    fontSize: "0.75rem",
    color: "text.secondary",
    verticalAlign: "baseline",
  },
  kioskLink: {
    fontSize: "0.8rem",
    fontWeight: 700,
    color: "primary.main",
  },
  popoverPaper: {
    p: 1.75,
    borderRadius: 2,
    border: "1px solid #CBD5E1",
    minWidth: 250,
  },
  popoverTitle: {
    display: "block",
    fontWeight: 800,
    color: "primary.main",
    mb: 1,
  },
  accountRow: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 1.5,
  },
  accountRole: {
    display: "block",
    fontWeight: 700,
    lineHeight: 1.2,
  },
  accountEmail: {
    color: "text.secondary",
    fontSize: "0.72rem",
  },
  fillButton: {
    minWidth: 48,
    py: 0.25,
    px: 1,
    fontSize: "0.72rem",
    fontWeight: 700,
    textTransform: "none",
  },
};
