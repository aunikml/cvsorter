import { Navigate, useLocation } from 'react-router-dom';
import { Alert, Box, CircularProgress, Paper, Typography } from '@mui/material';
import { useAuth } from '../context/AuthContext';

export default function ProtectedRoute({ children, permission = null, roles = null }) {
  const { isAuthenticated, loading, can, hasRole } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <Box
        sx={{
          minHeight: '60vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <CircularProgress size={32} />
      </Box>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  const missingPermission = permission && !can(permission);
  const missingRole = roles && !hasRole(...roles);

  if (missingPermission || missingRole) {
    return (
      <Paper sx={{ p: 4, maxWidth: 520, mx: 'auto', mt: 4 }}>
        <Typography variant="h6" sx={{ mb: 1 }}>
          Access Restricted
        </Typography>
        <Alert severity="warning">
          Your current role does not have permission to access this section.
        </Alert>
      </Paper>
    );
  }

  return children;
}
