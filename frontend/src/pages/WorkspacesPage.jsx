import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Grid2 as Grid,
  IconButton,
  LinearProgress,
  Paper,
  Skeleton,
  Stack,
  Tooltip,
  Typography,
} from '@mui/material';
import AddOutlinedIcon from '@mui/icons-material/AddOutlined';
import WorkOutlineIcon from '@mui/icons-material/WorkOutline';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import ArrowForwardOutlinedIcon from '@mui/icons-material/ArrowForwardOutlined';

import EmptyState from '../components/EmptyState';
import PageTransition from '../components/PageTransition';
import StatusChip from '../components/StatusChip';
import WorkspaceFormDialog from '../components/WorkspaceFormDialog';
import { useAuth } from '../context/AuthContext';
import { workspaceService } from '../services/api';

export default function WorkspacesPage() {
  const navigate = useNavigate();
  const { can } = useAuth();
  const canCreate = can('workspace:create');
  const canEdit = can('workspace:edit');
  const canDelete = can('workspace:delete');
  const [workspaces, setWorkspaces] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [formOpen, setFormOpen] = useState(false);
  const [editingWs, setEditingWs] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const loadWorkspaces = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await workspaceService.listWorkspaces();
      setWorkspaces(Array.isArray(data) ? data : data.results || []);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Unable to load recruitment workspaces.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWorkspaces();
  }, [loadWorkspaces]);

  const handleSaveWorkspace = async (payload) => {
    if (editingWs) {
      await workspaceService.updateWorkspace(editingWs.id, payload);
    } else {
      await workspaceService.createWorkspace(payload);
    }
    await loadWorkspaces();
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await workspaceService.deleteWorkspace(deleteTarget.id);
      setDeleteTarget(null);
      await loadWorkspaces();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to delete workspace.');
    } finally {
      setDeleting(false);
    }
  };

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
            <Typography variant="h4">Recruitment Workspaces</Typography>
            <Typography variant="body2" sx={{ mt: 0.5 }}>
              Organize CVs, Markdown extraction, and pgvector embeddings by active role or hiring requisition.
            </Typography>
          </Box>
          {canCreate && (
            <Button
              variant="contained"
              startIcon={<AddOutlinedIcon />}
              onClick={() => {
                setEditingWs(null);
                setFormOpen(true);
              }}
            >
              Create Recruitment Workspace
            </Button>
          )}
        </Stack>

        {error && <Alert severity="error">{error}</Alert>}

        {loading ? (
          <Grid container spacing={2.5}>
            {[1, 2, 3].map((n) => (
              <Grid key={n} size={{ xs: 12, md: 4 }}>
                <Skeleton variant="rounded" height={210} />
              </Grid>
            ))}
          </Grid>
        ) : workspaces.length === 0 ? (
          <EmptyState
            icon={<WorkOutlineIcon fontSize="medium" />}
            title="No recruitment workspaces yet"
            description="Create a recruitment workspace for a role before uploading CVs via local files, Google Drive, or CSV import."
            actionLabel={canCreate ? 'Create Recruitment Workspace' : undefined}
            onAction={
              canCreate
                ? () => {
                    setEditingWs(null);
                    setFormOpen(true);
                  }
                : undefined
            }
          />
        ) : (
          <Grid container spacing={2.5}>
            {workspaces.map((ws) => {
              const total = ws.total_cvs || 0;
              const processed = ws.processed_cvs || 0;
              const progressPct = total > 0 ? Math.round((processed / total) * 100) : 0;

              return (
                <Grid key={ws.id} size={{ xs: 12, md: 6, lg: 4 }}>
                  <Paper
                    sx={{
                      p: 2.5,
                      height: '100%',
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'space-between',
                      gap: 2,
                    }}
                  >
                    <Box>
                      <Stack
                        direction="row"
                        justifyContent="space-between"
                        alignItems="flex-start"
                        spacing={1}
                      >
                        <Typography variant="caption" sx={{ fontFamily: 'monospace' }}>
                          {ws.reference_number}
                        </Typography>
                        <StatusChip status={ws.status} />
                      </Stack>
                      <Typography variant="h6" sx={{ mt: 0.75 }}>
                        {ws.workspace_name}
                      </Typography>
                      <Typography variant="body2" sx={{ mt: 0.25 }}>
                        {ws.job_title} • {ws.department}
                      </Typography>
                    </Box>

                    <Box>
                      <Stack
                        direction="row"
                        justifyContent="space-between"
                        alignItems="center"
                        sx={{ mb: 0.75 }}
                      >
                        <Typography variant="caption" color="text.secondary">
                          {total} CV{total === 1 ? '' : 's'} ({processed} processed)
                        </Typography>
                        <Typography variant="caption" sx={{ fontWeight: 600 }}>
                          {progressPct}%
                        </Typography>
                      </Stack>
                      <LinearProgress
                        variant="determinate"
                        value={progressPct}
                        sx={{ height: 6, borderRadius: 3 }}
                      />
                    </Box>

                    <Stack
                      direction="row"
                      justifyContent="space-between"
                      alignItems="center"
                    >
                      <Typography variant="caption" color="text.secondary">
                        Created {new Date(ws.created_at).toLocaleDateString()}
                      </Typography>
                      <Stack direction="row" spacing={0.5}>
                        {canEdit && (
                          <Tooltip title="Edit Workspace">
                            <IconButton
                              size="small"
                              onClick={() => {
                                setEditingWs(ws);
                                setFormOpen(true);
                              }}
                            >
                              <EditOutlinedIcon fontSize="small" />
                            </IconButton>
                          </Tooltip>
                        )}
                        {canDelete && (
                          <Tooltip title="Delete Workspace">
                            <IconButton
                              size="small"
                              color="error"
                              onClick={() => setDeleteTarget(ws)}
                            >
                              <DeleteOutlineIcon fontSize="small" />
                            </IconButton>
                          </Tooltip>
                        )}
                        <Button
                          size="small"
                          endIcon={<ArrowForwardOutlinedIcon fontSize="small" />}
                          onClick={() => navigate(`/workspaces/${ws.id}`)}
                        >
                          Open
                        </Button>
                      </Stack>
                    </Stack>
                  </Paper>
                </Grid>
              );
            })}
          </Grid>
        )}

        <WorkspaceFormDialog
          open={formOpen}
          onClose={() => setFormOpen(false)}
          onSubmit={handleSaveWorkspace}
          initialData={editingWs}
        />

        <Dialog
          open={Boolean(deleteTarget)}
          onClose={() => setDeleteTarget(null)}
          maxWidth="xs"
          fullWidth
        >
          <DialogTitle>Confirm Workspace Deletion</DialogTitle>
          <DialogContent>
            <Typography variant="body2">
              Delete workspace "{deleteTarget?.workspace_name}" ({deleteTarget?.reference_number})?
              Original CV files on storage will be preserved safely.
            </Typography>
          </DialogContent>
          <DialogActions sx={{ px: 3, pb: 2.5 }}>
            <Button onClick={() => setDeleteTarget(null)} disabled={deleting}>
              Cancel
            </Button>
            <Button
              color="error"
              variant="contained"
              onClick={handleConfirmDelete}
              disabled={deleting}
            >
              {deleting ? 'Deleting...' : 'Confirm Delete'}
            </Button>
          </DialogActions>
        </Dialog>
      </Stack>
    </PageTransition>
  );
}
