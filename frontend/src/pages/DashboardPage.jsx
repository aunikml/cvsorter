import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert,
  Box,
  Button,
  Grid2 as Grid,
  Paper,
  Skeleton,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from '@mui/material';
import PeopleOutlineIcon from '@mui/icons-material/PeopleOutline';
import DescriptionOutlinedIcon from '@mui/icons-material/DescriptionOutlined';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutline';
import HourglassEmptyOutlinedIcon from '@mui/icons-material/HourglassEmptyOutlined';
import ErrorOutlineOutlinedIcon from '@mui/icons-material/ErrorOutlineOutlined';
import CloudUploadOutlinedIcon from '@mui/icons-material/CloudUploadOutlined';
import RefreshOutlinedIcon from '@mui/icons-material/RefreshOutlined';
import WorkOutlineIcon from '@mui/icons-material/WorkOutline';

import EmptyState from '../components/EmptyState';
import PageTransition from '../components/PageTransition';
import StatCard from '../components/StatCard';
import StatusChip from '../components/StatusChip';
import BRAC_IED from '../theme/brand';
import { dashboardService } from '../services/api';

const INITIAL_STATS = {
  total_candidates: 0,
  total_documents: 0,
  processed_documents: 0,
  pending_documents: 0,
  failed_documents: 0,
  duplicate_documents: 0,
  total_chunks: 0,
  recent_batches: [],
  recent_activity: [],
};

export default function DashboardPage() {
  const navigate = useNavigate();
  const [stats, setStats] = useState(INITIAL_STATS);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchStatistics = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await dashboardService.getStatistics();
      setStats({ ...INITIAL_STATS, ...data });
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          'Unable to reach backend API. Showing initial empty database status.'
      );
      setStats(INITIAL_STATS);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchStatistics();
  }, [fetchStatistics]);

  const hasDocuments = stats.total_documents > 0;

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
            <Typography variant="h4">Recruitment Intelligence Overview</Typography>
            <Typography variant="body2" sx={{ mt: 0.5 }}>
              Real-time status of your CV repository, background extraction pipeline, and candidate records.
            </Typography>
          </Box>
          <Stack direction="row" spacing={1.5}>
            <Button
              variant="outlined"
              startIcon={<RefreshOutlinedIcon />}
              onClick={fetchStatistics}
              disabled={loading}
            >
              Refresh
            </Button>
            <Button
              variant="outlined"
              startIcon={<WorkOutlineIcon />}
              onClick={() => navigate('/workspaces')}
            >
              Recruitment Workspaces
            </Button>
            <Button
              variant="contained"
              startIcon={<CloudUploadOutlinedIcon />}
              onClick={() => navigate('/workspaces')}
            >
              Intake CVs
            </Button>
          </Stack>
        </Stack>

        {error && (
          <Alert severity="info" variant="outlined">
            {error}
          </Alert>
        )}

        <Grid container spacing={2.5}>
          <Grid size={{ xs: 12, sm: 6, md: 2.4 }}>
            {loading ? (
              <Skeleton variant="rounded" height={118} />
            ) : (
              <StatCard
                title="Total Candidates"
                value={stats.total_candidates}
                subtitle="Unique candidate records"
                icon={<PeopleOutlineIcon />}
                accentColor={BRAC_IED.colors.orange}
              />
            )}
          </Grid>
          <Grid size={{ xs: 12, sm: 6, md: 2.4 }}>
            {loading ? (
              <Skeleton variant="rounded" height={118} />
            ) : (
              <StatCard
                title="Total Uploaded CVs"
                value={stats.total_documents}
                subtitle="PDF & DOCX files"
                icon={<DescriptionOutlinedIcon />}
                accentColor={BRAC_IED.colors.pantone432}
              />
            )}
          </Grid>
          <Grid size={{ xs: 12, sm: 6, md: 2.4 }}>
            {loading ? (
              <Skeleton variant="rounded" height={118} />
            ) : (
              <StatCard
                title="Processed CVs"
                value={stats.processed_documents}
                subtitle="Markdown & chunks ready"
                icon={<CheckCircleOutlineIcon />}
                accentColor={BRAC_IED.colors.green}
              />
            )}
          </Grid>
          <Grid size={{ xs: 12, sm: 6, md: 2.4 }}>
            {loading ? (
              <Skeleton variant="rounded" height={118} />
            ) : (
              <StatCard
                title="Pending Processing"
                value={stats.pending_documents}
                subtitle="Queued or running"
                icon={<HourglassEmptyOutlinedIcon />}
                accentColor={BRAC_IED.colors.yellow}
              />
            )}
          </Grid>
          <Grid size={{ xs: 12, sm: 6, md: 2.4 }}>
            {loading ? (
              <Skeleton variant="rounded" height={118} />
            ) : (
              <StatCard
                title="Failed Processing"
                value={stats.failed_documents}
                subtitle="Requires inspection"
                icon={<ErrorOutlineOutlinedIcon />}
                accentColor={BRAC_IED.colors.error}
              />
            )}
          </Grid>
        </Grid>

        {!loading && !hasDocuments ? (
          <EmptyState
            icon={<WorkOutlineIcon fontSize="medium" />}
            title="Your CV database is currently empty"
            description="Create a Recruitment Workspace first, then upload PDF or DOCX resumes locally, via Google Drive links/folders, or through a CSV import."
            actionLabel="Go to Recruitment Workspaces"
            onAction={() => navigate('/workspaces')}
          />
        ) : (
          <Grid container spacing={2.5}>
            <Grid size={{ xs: 12, lg: 6 }}>
              <Paper sx={{ p: 2.5, height: '100%' }}>
                <Typography variant="h6" sx={{ mb: 2 }}>
                  Recent Upload Batches
                </Typography>
                {stats.recent_batches.length === 0 ? (
                  <Typography variant="body2">No upload batches recorded yet.</Typography>
                ) : (
                  <TableContainer>
                    <Table size="small">
                      <TableHead>
                        <TableRow>
                          <TableCell>Batch ID</TableCell>
                          <TableCell align="right">Total</TableCell>
                          <TableCell align="right">Accepted</TableCell>
                          <TableCell align="right">Duplicates</TableCell>
                          <TableCell align="right">Rejected</TableCell>
                          <TableCell>Uploaded</TableCell>
                        </TableRow>
                      </TableHead>
                      <TableBody>
                        {stats.recent_batches.map((batch) => (
                          <TableRow key={batch.id} hover>
                            <TableCell sx={{ fontFamily: 'monospace', fontSize: '0.75rem' }}>
                              {String(batch.id).slice(0, 8)}
                            </TableCell>
                            <TableCell align="right">{batch.total_files}</TableCell>
                            <TableCell align="right">{batch.accepted_files}</TableCell>
                            <TableCell align="right">{batch.duplicate_files}</TableCell>
                            <TableCell align="right">{batch.rejected_files}</TableCell>
                            <TableCell>
                              {new Date(batch.created_at).toLocaleString()}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </TableContainer>
                )}
              </Paper>
            </Grid>

            <Grid size={{ xs: 12, lg: 6 }}>
              <Paper sx={{ p: 2.5, height: '100%' }}>
                <Typography variant="h6" sx={{ mb: 2 }}>
                  Processing Activity
                </Typography>
                {stats.recent_activity.length === 0 ? (
                  <Typography variant="body2">No background processing logs yet.</Typography>
                ) : (
                  <Stack spacing={1.25}>
                    {stats.recent_activity.map((item) => (
                      <Box
                        key={item.id}
                        sx={{
                          p: 1.5,
                          borderRadius: 2,
                          border: '1px solid #E8E8E8',
                          backgroundColor: '#F8F8F8',
                        }}
                      >
                        <Stack
                          direction="row"
                          justifyContent="space-between"
                          alignItems="center"
                          spacing={1}
                        >
                          <Typography variant="subtitle2" sx={{ color: 'text.primary' }}>
                            {item.filename} — {item.step}
                          </Typography>
                          <StatusChip status={item.status} />
                        </Stack>
                        <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.5 }}>
                          {item.message}
                        </Typography>
                      </Box>
                    ))}
                  </Stack>
                )}
              </Paper>
            </Grid>
          </Grid>
        )}
      </Stack>
    </PageTransition>
  );
}
