import { useCallback, useEffect, useState } from 'react';
import { Navigate, useNavigate, useParams } from 'react-router-dom';
import {
  Alert,
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  Grid2 as Grid,
  IconButton,
  Paper,
  Skeleton,
  Stack,
  Typography,
} from '@mui/material';
import ArrowBackOutlinedIcon from '@mui/icons-material/ArrowBackOutlined';
import AutoAwesomeOutlinedIcon from '@mui/icons-material/AutoAwesomeOutlined';
import CloudUploadOutlinedIcon from '@mui/icons-material/CloudUploadOutlined';
import DescriptionOutlinedIcon from '@mui/icons-material/DescriptionOutlined';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutline';
import HourglassEmptyOutlinedIcon from '@mui/icons-material/HourglassEmptyOutlined';
import ErrorOutlineOutlinedIcon from '@mui/icons-material/ErrorOutlineOutlined';
import ContentCopyOutlinedIcon from '@mui/icons-material/ContentCopyOutlined';
import PeopleOutlineIcon from '@mui/icons-material/PeopleOutline';
import CloseIcon from '@mui/icons-material/Close';

import PageTransition from '../components/PageTransition';
import StatCard from '../components/StatCard';
import StatusChip from '../components/StatusChip';
import WorkspaceCVCollection from '../components/WorkspaceCVCollection';
import WorkspaceFormDialog from '../components/WorkspaceFormDialog';
import WorkspaceJobDescriptionEditor from '../components/WorkspaceJobDescriptionEditor';
import WorkspaceUploadTabs from '../components/WorkspaceUploadTabs';
import RecruitmentBotTab from '../components/RecruitmentBotTab';
import BRAC_IED from '../theme/brand';
import { useAuth } from '../context/AuthContext';
import { workspaceService } from '../services/api';

const VALID_SECTIONS = new Set(['overview', 'job-description', 'collection', 'bot']);

export default function WorkspaceDetailPage() {
  const { id, section } = useParams();
  const navigate = useNavigate();
  const { can } = useAuth();
  const canUpload = can('cv:upload');
  const canEditWs = can('workspace:edit');
  const canDeleteWs = can('workspace:delete');

  const [workspace, setWorkspace] = useState(null);
  const [activity, setActivity] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [editOpen, setEditOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);

  const loadWorkspaceData = useCallback(async () => {
    setError('');
    try {
      const [wsData, actData] = await Promise.all([
        workspaceService.getWorkspace(id),
        workspaceService.getProcessingActivity(id),
      ]);
      setWorkspace(wsData);
      setActivity(actData);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Unable to load workspace details.');
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadWorkspaceData();
  }, [loadWorkspaceData, refreshKey]);

  const triggerRefresh = useCallback(() => {
    setRefreshKey((k) => k + 1);
  }, []);

  if (!section || !VALID_SECTIONS.has(section)) {
    return <Navigate to={`/workspaces/${id}/overview`} replace />;
  }

  if (loading) {
    return (
      <Stack spacing={2} sx={section === 'bot' ? { p: 3 } : undefined}>
        <Skeleton variant="rounded" height={110} />
        <Skeleton variant="rounded" height={340} />
      </Stack>
    );
  }

  if (error || !workspace) {
    return (
      <Stack spacing={2} sx={section === 'bot' ? { p: 3 } : undefined}>
        <Button
          startIcon={<ArrowBackOutlinedIcon />}
          onClick={() => navigate('/workspaces')}
          sx={{ alignSelf: 'flex-start' }}
        >
          Back to Workspaces
        </Button>
        <Alert severity="error">{error || 'Workspace not found.'}</Alert>
      </Stack>
    );
  }

  if (section === 'bot') {
    return <RecruitmentBotTab workspace={workspace} stats={activity?.stats || {}} />;
  }

  const stats = activity?.stats || {};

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
            <Stack direction="row" spacing={1.5} alignItems="center">
              <Typography variant="h4">{workspace.workspace_name}</Typography>
              <StatusChip status={workspace.status} />
            </Stack>
            <Typography variant="body2" sx={{ mt: 0.5 }}>
              {workspace.reference_number} • {workspace.job_title} ({workspace.department})
            </Typography>
          </Box>
          <Stack direction="row" spacing={1.5}>
            <Button
              variant="outlined"
              startIcon={<AutoAwesomeOutlinedIcon />}
              onClick={() => navigate(`/workspaces/${id}/bot`)}
            >
              Open AI Sorter Bot
            </Button>
            {canUpload && (
              <Button
                variant="contained"
                startIcon={<CloudUploadOutlinedIcon />}
                onClick={() => setUploadOpen(true)}
              >
                Upload CVs
              </Button>
            )}
          </Stack>
        </Stack>

        {section === 'overview' && (
          <Stack spacing={3}>
            <Grid container spacing={2.5}>
              <Grid size={{ xs: 12, sm: 6, md: 4, lg: 2 }}>
                <StatCard
                  title="Total CVs Received"
                  value={stats.total_cvs ?? 0}
                  icon={<DescriptionOutlinedIcon />}
                  accentColor={BRAC_IED.colors.orange}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6, md: 4, lg: 2 }}>
                <StatCard
                  title="Processed CVs"
                  value={stats.processed_cvs ?? 0}
                  icon={<CheckCircleOutlineIcon />}
                  accentColor={BRAC_IED.colors.green}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6, md: 4, lg: 2 }}>
                <StatCard
                  title="Pending CVs"
                  value={stats.pending_cvs ?? 0}
                  icon={<HourglassEmptyOutlinedIcon />}
                  accentColor={BRAC_IED.colors.yellow}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6, md: 4, lg: 2 }}>
                <StatCard
                  title="Failed CVs"
                  value={stats.failed_cvs ?? 0}
                  icon={<ErrorOutlineOutlinedIcon />}
                  accentColor={BRAC_IED.colors.error}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6, md: 4, lg: 2 }}>
                <StatCard
                  title="Duplicate CVs"
                  value={stats.duplicate_cvs ?? 0}
                  icon={<ContentCopyOutlinedIcon />}
                  accentColor={BRAC_IED.colors.blue}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6, md: 4, lg: 2 }}>
                <StatCard
                  title="Candidates"
                  value={stats.total_candidates ?? 0}
                  icon={<PeopleOutlineIcon />}
                  accentColor={BRAC_IED.colors.purple}
                />
              </Grid>
            </Grid>

            <Paper sx={{ p: 3 }}>
              <Stack
                direction={{ xs: 'column', sm: 'row' }}
                justifyContent="space-between"
                alignItems={{ xs: 'flex-start', sm: 'center' }}
                spacing={1.5}
                sx={{ mb: 1.5 }}
              >
                <Typography variant="h6">Role & Workspace Details</Typography>
                {(canEditWs || canDeleteWs) && (
                  <Stack direction="row" spacing={1}>
                    {canEditWs && (
                      <Button size="small" variant="outlined" onClick={() => setEditOpen(true)}>
                        Edit Workspace
                      </Button>
                    )}
                    {canEditWs && workspace.status !== 'archived' && (
                      <Button
                        size="small"
                        variant="outlined"
                        onClick={async () => {
                          await workspaceService.updateWorkspace(id, { status: 'archived' });
                          triggerRefresh();
                        }}
                      >
                        Archive
                      </Button>
                    )}
                    {canDeleteWs && (
                      <Button
                        size="small"
                        color="error"
                        variant="outlined"
                        onClick={() => setDeleteConfirmOpen(true)}
                      >
                        Delete
                      </Button>
                    )}
                  </Stack>
                )}
              </Stack>

              <Typography variant="body2" sx={{ mb: 2 }}>
                {workspace.description || 'No additional workspace notes provided.'}
              </Typography>

              {(workspace.expanded_job_description || workspace.job_description) && (
                <>
                  <Divider sx={{ my: 2 }} />
                  <Stack
                    direction={{ xs: 'column', sm: 'row' }}
                    justifyContent="space-between"
                    alignItems={{ xs: 'flex-start', sm: 'center' }}
                    spacing={1}
                    sx={{ mb: 0.75 }}
                  >
                    <Stack direction="row" spacing={1} alignItems="center">
                      <Typography variant="subtitle2">Job Description</Typography>
                      {workspace.expanded_job_description && (
                        <Chip
                          size="small"
                          color="primary"
                          variant="outlined"
                          label="AI-Expanded"
                          sx={{ height: 20, fontWeight: 500 }}
                        />
                      )}
                    </Stack>
                    <Button
                      size="small"
                      variant="text"
                      onClick={() => navigate(`/workspaces/${id}/job-description`)}
                    >
                      View / Edit Job Description
                    </Button>
                  </Stack>
                  <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>
                    {(() => {
                      const jdText =
                        workspace.expanded_job_description || workspace.job_description || '';
                      return jdText.length > 900 ? `${jdText.slice(0, 900)}…` : jdText;
                    })()}
                  </Typography>
                </>
              )}
            </Paper>
          </Stack>
        )}

        {section === 'job-description' && (
          <WorkspaceJobDescriptionEditor
            workspace={workspace}
            canEdit={canEditWs}
            onUpdated={triggerRefresh}
          />
        )}

        {section === 'collection' && (
          <WorkspaceCVCollection
            workspaceId={id}
            refreshKey={refreshKey}
            onMutate={triggerRefresh}
          />
        )}

        <Dialog
          open={uploadOpen}
          onClose={() => setUploadOpen(false)}
          maxWidth="md"
          fullWidth
        >
          <DialogTitle sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            Upload CVs to {workspace.workspace_name}
            <IconButton size="small" onClick={() => setUploadOpen(false)}>
              <CloseIcon fontSize="small" />
            </IconButton>
          </DialogTitle>
          <DialogContent dividers>
            <WorkspaceUploadTabs
              workspaceId={id}
              onIntakeComplete={() => {
                triggerRefresh();
              }}
            />
          </DialogContent>
        </Dialog>

        <WorkspaceFormDialog
          open={editOpen}
          onClose={() => setEditOpen(false)}
          initialData={workspace}
          onSubmit={async (payload) => {
            await workspaceService.updateWorkspace(id, payload);
            triggerRefresh();
          }}
        />

        <Dialog
          open={deleteConfirmOpen}
          onClose={() => setDeleteConfirmOpen(false)}
          maxWidth="xs"
          fullWidth
        >
          <DialogTitle>Confirm Workspace Deletion</DialogTitle>
          <DialogContent>
            <Typography variant="body2">
              Are you sure you want to delete &ldquo;{workspace.workspace_name}&rdquo;? Original CV files on disk will not be deleted.
            </Typography>
          </DialogContent>
          <DialogActions sx={{ px: 3, pb: 2.5 }}>
            <Button onClick={() => setDeleteConfirmOpen(false)}>Cancel</Button>
            <Button
              color="error"
              variant="contained"
              onClick={async () => {
                await workspaceService.deleteWorkspace(id);
                navigate('/workspaces');
              }}
            >
              Confirm Delete
            </Button>
          </DialogActions>
        </Dialog>
      </Stack>
    </PageTransition>
  );
}
