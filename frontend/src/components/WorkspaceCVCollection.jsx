import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  Grid2 as Grid,
  IconButton,
  InputAdornment,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Stack,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material';
import { DataGrid } from '@mui/x-data-grid';
import SearchOutlinedIcon from '@mui/icons-material/SearchOutlined';
import VisibilityOutlinedIcon from '@mui/icons-material/VisibilityOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import ReplayOutlinedIcon from '@mui/icons-material/ReplayOutlined';
import AutorenewOutlinedIcon from '@mui/icons-material/AutorenewOutlined';
import DownloadOutlinedIcon from '@mui/icons-material/DownloadOutlined';

import StatusChip from './StatusChip';
import { useAuth } from '../context/AuthContext';
import { documentService } from '../services/api';

const SOURCE_LABELS = {
  local_upload: 'Local Upload',
  google_drive_individual: 'Drive File',
  google_drive_folder: 'Drive Folder',
  csv_import: 'CSV Import',
};

export default function WorkspaceCVCollection({ workspaceId, refreshKey = 0, onMutate }) {
  const navigate = useNavigate();
  const { can } = useAuth();
  const canEdit = can('cv:edit');
  const canDelete = can('cv:delete');
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [sourceFilter, setSourceFilter] = useState('');
  const [selectionModel, setSelectionModel] = useState([]);

  // Edit modal
  const [editingDoc, setEditingDoc] = useState(null);
  const [editForm, setEditForm] = useState({
    full_name: '',
    email: '',
    phone: '',
    location: '',
  });
  const [replacementFile, setReplacementFile] = useState(null);
  const [savingEdit, setSavingEdit] = useState(false);

  // Delete confirmation modal
  const [deleteTarget, setDeleteTarget] = useState(null); // null | { mode: 'single' | 'bulk', doc?, count? }
  const [deleting, setDeleting] = useState(false);

  const loadDocuments = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = { page_size: 100 };
      if (search.trim()) params.search = search.trim();
      if (statusFilter) params.processing_status = statusFilter;
      if (sourceFilter) params.source_type = sourceFilter;
      const data = await documentService.listWorkspaceDocuments(workspaceId, params);
      const list = Array.isArray(data) ? data : data.results || [];
      setRows(list);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to load workspace CVs.');
      setRows([]);
    } finally {
      setLoading(false);
    }
  }, [workspaceId, search, statusFilter, sourceFilter]);

  useEffect(() => {
    const t = window.setTimeout(loadDocuments, 200);
    return () => window.clearTimeout(t);
  }, [loadDocuments, refreshKey]);

  const openEditModal = (doc) => {
    setEditingDoc(doc);
    setEditForm({
      full_name: doc.candidate_name || '',
      email: doc.candidate_email || '',
      phone: doc.candidate_phone || '',
      location: '',
    });
    setReplacementFile(null);
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    if (!editingDoc) return;
    setSavingEdit(true);
    try {
      await documentService.updateDocument(editingDoc.id, editForm);
      if (replacementFile) {
        await documentService.replaceDocumentFile(editingDoc.id, replacementFile);
      }
      setEditingDoc(null);
      await loadDocuments();
      if (onMutate) onMutate();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to update CV record.');
    } finally {
      setSavingEdit(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      if (deleteTarget.mode === 'single' && deleteTarget.doc) {
        await documentService.deleteDocument(deleteTarget.doc.id);
      } else if (deleteTarget.mode === 'bulk') {
        await documentService.bulkAction(workspaceId, 'delete', selectionModel);
        setSelectionModel([]);
      }
      setDeleteTarget(null);
      await loadDocuments();
      if (onMutate) onMutate();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to delete CV record(s).');
    } finally {
      setDeleting(false);
    }
  };

  const handleBulkAction = async (action) => {
    try {
      await documentService.bulkAction(workspaceId, action, selectionModel);
      if (action !== 'export_csv') {
        await loadDocuments();
        if (onMutate) onMutate();
      }
    } catch (err) {
      setError(err?.response?.data?.detail || `Bulk action '${action}' failed.`);
    }
  };

  const columns = useMemo(
    () => [
      {
        field: 'candidate_name',
        headerName: 'Candidate Name',
        flex: 1.1,
        minWidth: 160,
        valueGetter: (val) => val || 'Pending extraction',
      },
      {
        field: 'candidate_email',
        headerName: 'Email',
        flex: 1,
        minWidth: 170,
        valueGetter: (val) => val || '—',
      },
      {
        field: 'original_filename',
        headerName: 'CV Filename',
        flex: 1.2,
        minWidth: 180,
      },
      {
        field: 'source_type',
        headerName: 'Source',
        width: 120,
        valueGetter: (val) => SOURCE_LABELS[val] || val,
      },
      {
        field: 'processing_status',
        headerName: 'Processing Status',
        width: 155,
        renderCell: (params) => <StatusChip status={params.value} />,
      },
      {
        field: 'markdown_status',
        headerName: 'Markdown',
        width: 125,
        renderCell: (params) => <StatusChip status={params.value} />,
      },
      {
        field: 'vectorization_status',
        headerName: 'Vectorization',
        width: 130,
        renderCell: (params) => <StatusChip status={params.value} />,
      },
      {
        field: 'uploaded_at',
        headerName: 'Uploaded At',
        width: 160,
        valueFormatter: (val) => (val ? new Date(val).toLocaleString() : '—'),
      },
      {
        field: 'actions',
        headerName: 'Actions',
        width: 140,
        sortable: false,
        filterable: false,
        renderCell: (params) => (
          <Stack direction="row" spacing={0.5} alignItems="center" sx={{ height: '100%' }}>
            <Tooltip title="View CV & Markdown">
              <IconButton
                size="small"
                onClick={() => navigate(`/documents/${params.row.id}`)}
              >
                <VisibilityOutlinedIcon fontSize="small" />
              </IconButton>
            </Tooltip>
            {canEdit && (
              <Tooltip title="Edit Candidate / Replace File">
                <IconButton size="small" onClick={() => openEditModal(params.row)}>
                  <EditOutlinedIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            )}
            {canDelete && (
              <Tooltip title="Delete CV">
                <IconButton
                  size="small"
                  color="error"
                  onClick={() => setDeleteTarget({ mode: 'single', doc: params.row })}
                >
                  <DeleteOutlineIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            )}
          </Stack>
        ),
      },
    ],
    [navigate, canEdit, canDelete]
  );

  return (
    <Stack spacing={2.5}>
      {error && <Alert severity="error">{error}</Alert>}

      <Paper sx={{ p: 2 }}>
        <Grid container spacing={2} alignItems="center">
          <Grid size={{ xs: 12, md: 4 }}>
            <TextField
              fullWidth
              size="small"
              placeholder="Search candidate, email, or filename..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              InputProps={{
                startAdornment: (
                  <InputAdornment position="start">
                    <SearchOutlinedIcon fontSize="small" color="action" />
                  </InputAdornment>
                ),
              }}
            />
          </Grid>
          <Grid size={{ xs: 12, sm: 6, md: 3 }}>
            <FormControl fullWidth size="small">
              <InputLabel>Processing Status</InputLabel>
              <Select
                label="Processing Status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <MenuItem value="">All Statuses</MenuItem>
                <MenuItem value="uploaded">Uploaded</MenuItem>
                <MenuItem value="queued">Queued</MenuItem>
                <MenuItem value="extracting">Extracting</MenuItem>
                <MenuItem value="markdown_generated">Markdown Generated</MenuItem>
                <MenuItem value="vectorizing">Vectorizing</MenuItem>
                <MenuItem value="completed">Completed</MenuItem>
                <MenuItem value="failed">Failed</MenuItem>
                <MenuItem value="duplicate">Duplicate</MenuItem>
              </Select>
            </FormControl>
          </Grid>
          <Grid size={{ xs: 12, sm: 6, md: 3 }}>
            <FormControl fullWidth size="small">
              <InputLabel>Source</InputLabel>
              <Select
                label="Source"
                value={sourceFilter}
                onChange={(e) => setSourceFilter(e.target.value)}
              >
                <MenuItem value="">All Sources</MenuItem>
                <MenuItem value="local_upload">Local Upload</MenuItem>
                <MenuItem value="google_drive_individual">Google Drive File</MenuItem>
                <MenuItem value="google_drive_folder">Google Drive Folder</MenuItem>
                <MenuItem value="csv_import">CSV Import</MenuItem>
              </Select>
            </FormControl>
          </Grid>
          <Grid size={{ xs: 12, md: 2 }}>
            <Button
              fullWidth
              variant="outlined"
              startIcon={<DownloadOutlinedIcon />}
              onClick={() => handleBulkAction('export_csv')}
            >
              Export CSV
            </Button>
          </Grid>
        </Grid>

        {selectionModel.length > 0 && (canEdit || canDelete) && (
          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            spacing={1.5}
            alignItems={{ xs: 'flex-start', sm: 'center' }}
            sx={{
              mt: 2,
              pt: 2,
              borderTop: '1px solid #E8E8E8',
            }}
          >
            <Typography variant="subtitle2">
              {selectionModel.length} selected
            </Typography>
            {canEdit && (
              <Button
                size="small"
                variant="outlined"
                startIcon={<ReplayOutlinedIcon />}
                onClick={() => handleBulkAction('retry')}
              >
                Retry Failed
              </Button>
            )}
            {canEdit && (
              <Button
                size="small"
                variant="outlined"
                startIcon={<AutorenewOutlinedIcon />}
                onClick={() => handleBulkAction('reprocess')}
              >
                Reprocess Selected
              </Button>
            )}
            {canDelete && (
              <Button
                size="small"
                color="error"
                variant="outlined"
                startIcon={<DeleteOutlineIcon />}
                onClick={() =>
                  setDeleteTarget({ mode: 'bulk', count: selectionModel.length })
                }
              >
                Delete Selected
              </Button>
            )}
          </Stack>
        )}
      </Paper>

      <Paper sx={{ width: '100%', overflow: 'hidden' }}>
        <Box sx={{ height: 520, width: '100%' }}>
          <DataGrid
            rows={rows}
            columns={columns}
            loading={loading}
            checkboxSelection
            disableRowSelectionOnClick
            rowSelectionModel={selectionModel}
            onRowSelectionModelChange={(newSelection) =>
              setSelectionModel(newSelection)
            }
            pageSizeOptions={[10, 25, 50]}
            initialState={{
              pagination: { paginationModel: { pageSize: 25, page: 0 } },
            }}
            sx={{ border: 0 }}
          />
        </Box>
      </Paper>

      {/* Edit Candidate / Replace CV Dialog */}
      <Dialog
        open={Boolean(editingDoc)}
        onClose={() => setEditingDoc(null)}
        fullWidth
        maxWidth="sm"
      >
        <form onSubmit={handleSaveEdit}>
          <DialogTitle>Edit CV & Candidate Record</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <TextField
                label="Candidate Name"
                value={editForm.full_name}
                onChange={(e) => setEditForm({ ...editForm, full_name: e.target.value })}
                fullWidth
              />
              <TextField
                label="Email"
                type="email"
                value={editForm.email}
                onChange={(e) => setEditForm({ ...editForm, email: e.target.value })}
                fullWidth
              />
              <TextField
                label="Phone"
                value={editForm.phone}
                onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })}
                fullWidth
              />
              <TextField
                label="Location"
                value={editForm.location}
                onChange={(e) => setEditForm({ ...editForm, location: e.target.value })}
                fullWidth
              />
              <Box>
                <Typography variant="subtitle2" sx={{ mb: 0.75 }}>
                  Replace CV File (Optional)
                </Typography>
                <Button variant="outlined" component="label" size="small">
                  {replacementFile ? replacementFile.name : 'Choose PDF or DOCX'}
                  <input
                    type="file"
                    hidden
                    accept=".pdf,.docx"
                    onChange={(e) => {
                      if (e.target.files?.[0]) setReplacementFile(e.target.files[0]);
                    }}
                  />
                </Button>
              </Box>
            </Stack>
          </DialogContent>
          <DialogActions sx={{ px: 3, pb: 2.5 }}>
            <Button onClick={() => setEditingDoc(null)} disabled={savingEdit}>
              Cancel
            </Button>
            <Button type="submit" variant="contained" disabled={savingEdit}>
              {savingEdit ? 'Saving...' : 'Save Changes'}
            </Button>
          </DialogActions>
        </form>
      </Dialog>

      {/* Delete Confirmation Dialog */}
      <Dialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        maxWidth="xs"
        fullWidth
      >
        <DialogTitle>Confirm CV Deletion</DialogTitle>
        <DialogContent>
          <Typography variant="body2">
            {deleteTarget?.mode === 'bulk'
              ? `Remove ${deleteTarget.count} selected CV record(s) and their associated vector chunks?`
              : `Remove "${deleteTarget?.doc?.original_filename}" and its associated vector chunks from this workspace?`}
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
  );
}
