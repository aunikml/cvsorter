import { useCallback, useEffect, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Chip,
  Divider,
  Grid2 as Grid,
  Paper,
  Skeleton,
  Stack,
  Typography,
} from '@mui/material';
import RefreshOutlinedIcon from '@mui/icons-material/RefreshOutlined';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutline';
import WarningAmberOutlinedIcon from '@mui/icons-material/WarningAmberOutlined';

import PageTransition from '../components/PageTransition';
import { systemService } from '../services/api';

function HealthRow({ label, ok, detail }) {
  return (
    <Stack
      direction="row"
      justifyContent="space-between"
      alignItems="center"
      sx={{ py: 1 }}
    >
      <Box>
        <Typography variant="body2" sx={{ fontWeight: 600, color: 'text.primary' }}>
          {label}
        </Typography>
        {detail && (
          <Typography variant="caption" color="text.secondary">
            {detail}
          </Typography>
        )}
      </Box>
      <Chip
        size="small"
        icon={ok ? <CheckCircleOutlineIcon /> : <WarningAmberOutlinedIcon />}
        label={ok ? 'Connected / Ready' : 'Attention Needed'}
        color={ok ? 'success' : 'warning'}
        variant="outlined"
      />
    </Stack>
  );
}

export default function SystemSettingsPage() {
  const [statusData, setStatusData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadStatus = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await systemService.getStatus();
      setStatusData(data);
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          'Unable to reach backend /api/system/status/ endpoint.'
      );
      setStatusData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  return (
    <PageTransition>
      <Stack spacing={3}>
        <Stack
          direction={{ xs: 'column', sm: 'row' }}
          justifyContent="space-between"
          alignItems={{ xs: 'flex-start', sm: 'center' }}
          spacing={2}
        >
          <Box>
            <Typography variant="h4">System Settings & Infrastructure Status</Typography>
            <Typography variant="body2" sx={{ mt: 0.5 }}>
              Inspect backend configuration readiness. API keys and database credentials are stored securely on the server and never exposed to the browser.
            </Typography>
          </Box>
          <Button
            variant="outlined"
            startIcon={<RefreshOutlinedIcon />}
            onClick={loadStatus}
            disabled={loading}
          >
            Re-check Services
          </Button>
        </Stack>

        {error && <Alert severity="warning">{error}</Alert>}

        {loading ? (
          <Skeleton variant="rounded" height={260} />
        ) : statusData ? (
          <Grid container spacing={2.5}>
            <Grid size={{ xs: 12, md: 6 }}>
              <Paper sx={{ p: 2.5, height: '100%' }}>
                <Typography variant="h6" sx={{ mb: 1.5 }}>
                  Database & Vector Store
                </Typography>
                <HealthRow
                  label="PostgreSQL Connection"
                  ok={Boolean(statusData.database?.connected)}
                  detail={`${statusData.database?.host}:${statusData.database?.port} / ${statusData.database?.name}`}
                />
                <Divider />
                <HealthRow
                  label="pgvector Extension"
                  ok={Boolean(statusData.database?.pgvector_installed)}
                  detail={
                    statusData.database?.pgvector_version
                      ? `Version ${statusData.database.pgvector_version}`
                      : 'Extension not detected'
                  }
                />
                {statusData.database?.error && (
                  <Alert severity="error" sx={{ mt: 1.5 }}>
                    {statusData.database.error}
                  </Alert>
                )}
              </Paper>
            </Grid>

            <Grid size={{ xs: 12, md: 6 }}>
              <Paper sx={{ p: 2.5, height: '100%' }}>
                <Typography variant="h6" sx={{ mb: 1.5 }}>
                  Embedding & AI Configuration
                </Typography>
                <HealthRow
                  label="Gemini API Key"
                  ok={Boolean(statusData.embedding?.api_key_configured)}
                  detail="Loaded strictly via backend environment variables"
                />
                <Divider />
                <HealthRow
                  label="Embedding Model"
                  ok={Boolean(statusData.embedding?.embedding_model)}
                  detail={`${statusData.embedding?.embedding_model} (${statusData.embedding?.embedding_dimensions} dimensions)`}
                />
                <Divider />
                <HealthRow
                  label="OCR Foundation (Tesseract)"
                  ok={Boolean(statusData.ocr?.tesseract_available)}
                  detail="Fallback for scanned image-only PDFs"
                />
                <Divider />
                <HealthRow
                  label="Google Drive Integration"
                  ok={Boolean(statusData.google_drive?.configured)}
                  detail={`Auth mode: ${statusData.google_drive?.auth_mode || 'service_account'} (credentials stored server-side)`}
                />
              </Paper>
            </Grid>

            <Grid size={{ xs: 12, md: 6 }}>
              <Paper sx={{ p: 2.5, height: '100%' }}>
                <Typography variant="h6" sx={{ mb: 1.5 }}>
                  Background Workers (Celery & Redis)
                </Typography>
                <HealthRow
                  label="Redis Message Broker"
                  ok={Boolean(statusData.redis?.connected && !statusData.redis?.error)}
                  detail={
                    statusData.redis?.error ||
                    (statusData.redis?.version
                      ? `Redis ${statusData.redis.version} ping succeeded`
                      : 'Broker ping succeeded')
                  }
                />
                <Divider />
                <HealthRow
                  label="Celery Worker Pool"
                  ok={Boolean(statusData.celery?.online)}
                  detail={
                    statusData.celery?.online
                      ? `${statusData.celery.worker_count} active (${(statusData.celery.workers || []).join(', ')})`
                      : statusData.celery?.error || 'No workers responding'
                  }
                />
              </Paper>
            </Grid>

            <Grid size={{ xs: 12, md: 6 }}>
              <Paper sx={{ p: 2.5, height: '100%' }}>
                <Typography variant="h6" sx={{ mb: 1.5 }}>
                  Security & Upload Policies
                </Typography>
                <Stack spacing={1}>
                  <Typography variant="body2">
                    <strong>API Auth Enforcement:</strong>{' '}
                    {statusData.security?.require_api_auth ? 'Required' : 'Local Dev Mode'}
                  </Typography>
                  <Typography variant="body2">
                    <strong>Max Upload Size:</strong>{' '}
                    {statusData.security?.max_upload_file_size_mb} MB per CV
                  </Typography>
                  <Typography variant="body2">
                    <strong>Allowed Extensions:</strong>{' '}
                    {(statusData.security?.allowed_extensions || []).join(', ')}
                  </Typography>
                  <Typography variant="body2">
                    <strong>Authenticated User:</strong>{' '}
                    {statusData.security?.authenticated_user || 'Not signed in'}
                  </Typography>
                </Stack>
              </Paper>
            </Grid>
          </Grid>
        ) : null}
      </Stack>
    </PageTransition>
  );
}
