import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Checkbox,
  Divider,
  FormControl,
  FormControlLabel,
  Grid2 as Grid,
  InputLabel,
  LinearProgress,
  MenuItem,
  Paper,
  Select,
  Stack,
  Tab,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Tabs,
  TextField,
  Typography,
} from '@mui/material';
import CloudUploadOutlinedIcon from '@mui/icons-material/CloudUploadOutlined';
import AddLinkOutlinedIcon from '@mui/icons-material/AddLinkOutlined';
import FolderOutlinedIcon from '@mui/icons-material/FolderOutlined';
import TableChartOutlinedIcon from '@mui/icons-material/TableChartOutlined';

import StatusChip from './StatusChip';
import { documentService } from '../services/api';

const TERMINAL_STATUSES = new Set(['completed', 'failed', 'duplicate', 'rejected']);

export default function WorkspaceUploadTabs({ workspaceId, onIntakeComplete }) {
  const [activeTab, setActiveTab] = useState(0);

  // Method A: Individual Upload (Local + Drive File)
  const singleInputRef = useRef(null);
  const [singleFile, setSingleFile] = useState(null);
  const [singleDriveUrl, setSingleDriveUrl] = useState('');

  // Method B: Bulk Upload (Multi-file + Drive Folder)
  const bulkInputRef = useRef(null);
  const [bulkFiles, setBulkFiles] = useState([]);
  const [folderUrl, setFolderUrl] = useState('');
  const [includeNested, setIncludeNested] = useState(false);
  const [folderSummary, setFolderSummary] = useState(null);

  // Method C: CSV Import
  const csvInputRef = useRef(null);
  const [csvFile, setCsvFile] = useState(null);
  const [csvPreview, setCsvPreview] = useState(null);
  const [selectedUrlColumn, setSelectedUrlColumn] = useState('');

  // Shared intake progress & polling
  const [submitting, setSubmitting] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState('');
  const [batchResult, setBatchResult] = useState(null);
  const [results, setResults] = useState([]);

  const handleBatchAccepted = useCallback(
    (response, extraSummary = null) => {
      setBatchResult(response.batch);
      setResults(response.results || []);
      setFolderSummary(extraSummary);
      if (onIntakeComplete) {
        onIntakeComplete();
      }
    },
    [onIntakeComplete]
  );

  // Poll active ingested documents AND in-progress CSV/bulk batches
  const pollActiveDocuments = useCallback(async () => {
    let changed = false;

    if (
      batchResult?.id &&
      (batchResult.batch_status === 'in_progress' || batchResult.batch_status === 'pending')
    ) {
      try {
        const freshBatch = await documentService.getImportBatch(batchResult.id);
        setBatchResult(freshBatch);
        changed = true;
      } catch {
        // ignore transient poll errors
      }
    }

    const activeIds = results
      .filter((r) => r.document_id && !TERMINAL_STATUSES.has(r.status))
      .map((r) => r.document_id);
    if (activeIds.length > 0) {
      const settled = await Promise.allSettled(
        activeIds.map((id) => documentService.getDocumentStatus(id))
      );
      const updatedMap = new Map();
      settled.forEach((item) => {
        if (item.status === 'fulfilled') {
          updatedMap.set(item.value.id, item.value);
        }
      });
      if (updatedMap.size > 0) {
        changed = true;
        setResults((prev) =>
          prev.map((row) => {
            const fresh = updatedMap.get(row.document_id);
            if (!fresh) return row;
            return {
              ...row,
              status: fresh.processing_status,
              error: fresh.processing_error || row.error,
            };
          })
        );
      }
    }

    if (changed && onIntakeComplete) {
      onIntakeComplete();
    }
  }, [batchResult, results, onIntakeComplete]);

  useEffect(() => {
    const batchActive =
      batchResult?.id &&
      (batchResult.batch_status === 'in_progress' || batchResult.batch_status === 'pending');
    const docsActive = results.some(
      (r) => r.document_id && !TERMINAL_STATUSES.has(r.status)
    );
    if (!batchActive && !docsActive) return undefined;
    const timer = window.setInterval(pollActiveDocuments, 2500);
    return () => window.clearInterval(timer);
  }, [batchResult, results, pollActiveDocuments]);

  // Handlers
  const handleSingleLocalUpload = async () => {
    if (!singleFile) return;
    setSubmitting(true);
    setProgress(0);
    setError('');
    try {
      const data = await documentService.uploadSingleInWorkspace(
        workspaceId,
        singleFile,
        (e) => e.total && setProgress(Math.round((e.loaded * 100) / e.total))
      );
      setSingleFile(null);
      handleBatchAccepted(data);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Single file upload failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSingleDriveImport = async () => {
    if (!singleDriveUrl.trim()) return;
    setSubmitting(true);
    setError('');
    try {
      const data = await documentService.importDriveFile(
        workspaceId,
        singleDriveUrl.trim()
      );
      setSingleDriveUrl('');
      handleBatchAccepted(data);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Google Drive file import failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleBulkLocalUpload = async () => {
    if (bulkFiles.length === 0) return;
    setSubmitting(true);
    setProgress(0);
    setError('');
    try {
      const data = await documentService.uploadBulkInWorkspace(
        workspaceId,
        bulkFiles,
        (e) => e.total && setProgress(Math.round((e.loaded * 100) / e.total))
      );
      setBulkFiles([]);
      handleBatchAccepted(data);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Bulk local upload failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleFolderImport = async () => {
    if (!folderUrl.trim()) return;
    setSubmitting(true);
    setError('');
    try {
      const data = await documentService.importDriveFolder(
        workspaceId,
        folderUrl.trim(),
        includeNested
      );
      setFolderUrl('');
      handleBatchAccepted(data, data.summary || null);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Google Drive folder import failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleCsvPreview = async (fileToPreview, overrideColumn = '') => {
    if (!fileToPreview) return;
    setSubmitting(true);
    setError('');
    try {
      const preview = await documentService.previewCsvImport(
        workspaceId,
        fileToPreview,
        overrideColumn
      );
      setCsvPreview(preview);
      setSelectedUrlColumn(preview.detected_url_column || '');
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to parse CSV file.');
      setCsvPreview(null);
    } finally {
      setSubmitting(false);
    }
  };

  const handleCsvConfirm = async () => {
    if (!csvFile) return;
    setSubmitting(true);
    setError('');
    try {
      const data = await documentService.confirmCsvImport(
        workspaceId,
        csvFile,
        selectedUrlColumn
      );
      setCsvFile(null);
      setCsvPreview(null);
      handleBatchAccepted(data);
    } catch (err) {
      setError(err?.response?.data?.detail || 'CSV import failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Stack spacing={3}>
      <Paper sx={{ p: 2.5 }}>
        <Tabs
          value={activeTab}
          onChange={(_, val) => {
            setActiveTab(val);
            setError('');
          }}
          sx={{ borderBottom: '1px solid #E2E8F0', mb: 3 }}
        >
          <Tab label="1. Individual Upload" />
          <Tab label="2. Bulk Upload" />
          <Tab label="3. CSV Import" />
        </Tabs>

        {error && (
          <Alert severity="error" sx={{ mb: 2.5 }}>
            {error}
          </Alert>
        )}

        {submitting && progress > 0 && (
          <Box sx={{ mb: 2.5 }}>
            <LinearProgress variant="determinate" value={progress} />
            <Typography variant="caption" color="text.secondary">
              Uploading: {progress}%
            </Typography>
          </Box>
        )}

        {/* TAB 0: INDIVIDUAL UPLOAD */}
        {activeTab === 0 && (
          <Grid container spacing={3}>
            <Grid size={{ xs: 12, md: 6 }}>
              <Paper variant="outlined" sx={{ p: 2.5, height: '100%' }}>
                <Typography variant="h6" sx={{ mb: 1 }}>
                  Local File Upload (PDF / DOCX)
                </Typography>
                <Typography variant="body2" sx={{ mb: 2 }}>
                  Upload a single CV document directly from your computer.
                </Typography>
                <Box
                  onClick={() => singleInputRef.current?.click()}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    if (e.dataTransfer.files?.[0]) {
                      setSingleFile(e.dataTransfer.files[0]);
                    }
                  }}
                  sx={{
                    p: 3,
                    border: '2px dashed #CBD5E1',
                    borderRadius: 2,
                    textAlign: 'center',
                    cursor: 'pointer',
                    mb: 2,
                  }}
                >
                  <input
                    ref={singleInputRef}
                    type="file"
                    hidden
                    accept=".pdf,.docx"
                    onChange={(e) => {
                      if (e.target.files?.[0]) setSingleFile(e.target.files[0]);
                      e.target.value = '';
                    }}
                  />
                  <CloudUploadOutlinedIcon color="primary" sx={{ fontSize: 32, mb: 0.5 }} />
                  <Typography variant="body2">
                    {singleFile ? singleFile.name : 'Click or drop a single PDF / DOCX here'}
                  </Typography>
                </Box>
                <Button
                  variant="contained"
                  fullWidth
                  disabled={!singleFile || submitting}
                  onClick={handleSingleLocalUpload}
                >
                  {submitting ? 'Uploading...' : 'Upload Individual CV'}
                </Button>
              </Paper>
            </Grid>

            <Grid size={{ xs: 12, md: 6 }}>
              <Paper variant="outlined" sx={{ p: 2.5, height: '100%' }}>
                <Typography variant="h6" sx={{ mb: 1 }}>
                  Google Drive File Link
                </Typography>
                <Typography variant="body2" sx={{ mb: 2 }}>
                  Paste a Google Drive file URL. The backend verifies access and downloads via Google Drive API.
                </Typography>
                <Stack spacing={2}>
                  <TextField
                    label="Google Drive File URL"
                    placeholder="https://drive.google.com/file/d/..."
                    value={singleDriveUrl}
                    onChange={(e) => setSingleDriveUrl(e.target.value)}
                    fullWidth
                  />
                  <Button
                    variant="contained"
                    color="secondary"
                    startIcon={<AddLinkOutlinedIcon />}
                    disabled={!singleDriveUrl.trim() || submitting}
                    onClick={handleSingleDriveImport}
                  >
                    {submitting ? 'Importing...' : 'Import from Google Drive'}
                  </Button>
                </Stack>
              </Paper>
            </Grid>
          </Grid>
        )}

        {/* TAB 1: BULK UPLOAD */}
        {activeTab === 1 && (
          <Grid container spacing={3}>
            <Grid size={{ xs: 12, md: 6 }}>
              <Paper variant="outlined" sx={{ p: 2.5, height: '100%' }}>
                <Typography variant="h6" sx={{ mb: 1 }}>
                  Local Bulk Upload
                </Typography>
                <Typography variant="body2" sx={{ mb: 2 }}>
                  Select or drag multiple PDF and DOCX files for parallel ingestion and SHA-256 deduplication.
                </Typography>
                <Box
                  onClick={() => bulkInputRef.current?.click()}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    if (e.dataTransfer.files?.length) {
                      setBulkFiles((prev) => [...prev, ...Array.from(e.dataTransfer.files)]);
                    }
                  }}
                  sx={{
                    p: 3,
                    border: '2px dashed #CBD5E1',
                    borderRadius: 2,
                    textAlign: 'center',
                    cursor: 'pointer',
                    mb: 2,
                  }}
                >
                  <input
                    ref={bulkInputRef}
                    type="file"
                    hidden
                    multiple
                    accept=".pdf,.docx"
                    onChange={(e) => {
                      if (e.target.files?.length) {
                        setBulkFiles((prev) => [...prev, ...Array.from(e.target.files)]);
                      }
                      e.target.value = '';
                    }}
                  />
                  <CloudUploadOutlinedIcon color="primary" sx={{ fontSize: 32, mb: 0.5 }} />
                  <Typography variant="body2">
                    {bulkFiles.length > 0
                      ? `${bulkFiles.length} file(s) selected`
                      : 'Click or drop multiple PDF / DOCX files here'}
                  </Typography>
                </Box>
                <Stack direction="row" spacing={1.5}>
                  <Button
                    variant="outlined"
                    onClick={() => setBulkFiles([])}
                    disabled={bulkFiles.length === 0 || submitting}
                  >
                    Clear
                  </Button>
                  <Button
                    variant="contained"
                    fullWidth
                    disabled={bulkFiles.length === 0 || submitting}
                    onClick={handleBulkLocalUpload}
                  >
                    {submitting ? 'Uploading Batch...' : `Upload ${bulkFiles.length || ''} CVs`}
                  </Button>
                </Stack>
              </Paper>
            </Grid>

            <Grid size={{ xs: 12, md: 6 }}>
              <Paper variant="outlined" sx={{ p: 2.5, height: '100%' }}>
                <Typography variant="h6" sx={{ mb: 1 }}>
                  Google Drive Folder Import
                </Typography>
                <Typography variant="body2" sx={{ mb: 2 }}>
                  Import all supported PDF/DOCX files from a Google Drive folder with pagination and unsupported file reporting.
                </Typography>
                <Stack spacing={1.5}>
                  <TextField
                    label="Google Drive Folder URL"
                    placeholder="https://drive.google.com/drive/folders/..."
                    value={folderUrl}
                    onChange={(e) => setFolderUrl(e.target.value)}
                    fullWidth
                  />
                  <FormControlLabel
                    control={
                      <Checkbox
                        checked={includeNested}
                        onChange={(e) => setIncludeNested(e.target.checked)}
                      />
                    }
                    label="Include nested subfolders"
                  />
                  <Button
                    variant="contained"
                    color="secondary"
                    startIcon={<FolderOutlinedIcon />}
                    disabled={!folderUrl.trim() || submitting}
                    onClick={handleFolderImport}
                  >
                    {submitting ? 'Scanning & Importing...' : 'Import Drive Folder'}
                  </Button>
                </Stack>
              </Paper>
            </Grid>
          </Grid>
        )}

        {/* TAB 2: CSV IMPORT */}
        {activeTab === 2 && (
          <Stack spacing={2.5}>
            <Paper variant="outlined" sx={{ p: 2.5 }}>
              <Stack
                direction={{ xs: 'column', sm: 'row' }}
                justifyContent="space-between"
                alignItems={{ xs: 'flex-start', sm: 'center' }}
                spacing={2}
              >
                <Box>
                  <Typography variant="h6">CSV-Based Google Drive Import</Typography>
                  <Typography variant="body2">
                    Upload a CSV with Google Drive CV links. Preview the first 10 rows, verify or map the URL column, and confirm import.
                  </Typography>
                </Box>
                <Button
                  variant="outlined"
                  startIcon={<TableChartOutlinedIcon />}
                  onClick={() => csvInputRef.current?.click()}
                >
                  {csvFile ? csvFile.name : 'Select CSV File'}
                </Button>
                <input
                  ref={csvInputRef}
                  type="file"
                  hidden
                  accept=".csv,text/csv"
                  onChange={(e) => {
                    const chosen = e.target.files?.[0];
                    if (chosen) {
                      setCsvFile(chosen);
                      handleCsvPreview(chosen);
                    }
                    e.target.value = '';
                  }}
                />
              </Stack>
            </Paper>

            {csvPreview && (
              <Paper variant="outlined" sx={{ p: 2.5 }}>
                <Stack spacing={2}>
                  <Stack
                    direction={{ xs: 'column', sm: 'row' }}
                    justifyContent="space-between"
                    alignItems={{ xs: 'flex-start', sm: 'center' }}
                    spacing={2}
                  >
                    <Box>
                      <Typography variant="h6">CSV Preview (First 10 Rows)</Typography>
                      <Typography variant="caption" color="text.secondary">
                        Total rows: {csvPreview.total_rows} • Valid Drive URLs: {csvPreview.valid_count} • Invalid: {csvPreview.invalid_count}
                      </Typography>
                    </Box>

                    <FormControl size="small" sx={{ minWidth: 240 }}>
                      <InputLabel>Google Drive URL Column</InputLabel>
                      <Select
                        label="Google Drive URL Column"
                        value={selectedUrlColumn}
                        onChange={(e) => {
                          setSelectedUrlColumn(e.target.value);
                          handleCsvPreview(csvFile, e.target.value);
                        }}
                      >
                        {(csvPreview.columns || []).map((col) => (
                          <MenuItem key={col} value={col}>
                            {col}
                          </MenuItem>
                        ))}
                      </Select>
                    </FormControl>
                  </Stack>

                  <TableContainer>
                    <Table size="small">
                      <TableHead>
                        <TableRow>
                          <TableCell>Row</TableCell>
                          <TableCell>Candidate Name</TableCell>
                          <TableCell>Email</TableCell>
                          <TableCell>Drive URL</TableCell>
                          <TableCell>Validation</TableCell>
                        </TableRow>
                      </TableHead>
                      <TableBody>
                        {(csvPreview.preview_rows || []).map((row) => (
                          <TableRow key={row.row_number}>
                            <TableCell>{row.row_number}</TableCell>
                            <TableCell>{row.candidate_name || '—'}</TableCell>
                            <TableCell>{row.candidate_email || '—'}</TableCell>
                            <TableCell sx={{ maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                              {row.url || '—'}
                            </TableCell>
                            <TableCell>
                              <StatusChip status={row.valid ? 'completed' : 'failed'} />
                              {row.error && (
                                <Typography variant="caption" color="error.main" display="block">
                                  {row.error}
                                </Typography>
                              )}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </TableContainer>

                  <Divider />
                  <Stack direction="row" justifyContent="flex-end" spacing={1.5}>
                    <Button
                      variant="outlined"
                      onClick={() => {
                        setCsvFile(null);
                        setCsvPreview(null);
                      }}
                    >
                      Cancel
                    </Button>
                    <Button
                      variant="contained"
                      disabled={submitting || !selectedUrlColumn || csvPreview.valid_count === 0}
                      onClick={handleCsvConfirm}
                    >
                      {submitting
                        ? 'Importing CVs...'
                        : `Confirm Import (${csvPreview.valid_count} Valid)`}
                    </Button>
                  </Stack>
                </Stack>
              </Paper>
            )}
          </Stack>
        )}
      </Paper>

      {folderSummary && (
        <Alert severity="info" variant="outlined">
          <strong>Google Drive Folder Summary:</strong> Discovered {folderSummary.total_discovered} • Supported {folderSummary.supported_files} • Downloaded {folderSummary.successfully_downloaded} • Duplicates Skipped {folderSummary.duplicates_skipped} • Failed {folderSummary.failed_downloads} • Unsupported {folderSummary.unsupported_files?.length || 0}
        </Alert>
      )}

      {batchResult && (
        <Paper sx={{ p: 2.5 }}>
          <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
            <Typography variant="h6">Import Batch Status</Typography>
            <StatusChip status={batchResult.batch_status} />
          </Stack>
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1.5 }}>
            Batch {batchResult.id} • Total: {batchResult.total_files} • Completed:{' '}
            {batchResult.successful_files} • Duplicates: {batchResult.duplicate_files} •
            Failed/Rejected: {batchResult.failed_files}
          </Typography>
          {batchResult.total_files > 0 && (
            <Box sx={{ mb: 2 }}>
              <LinearProgress
                variant="determinate"
                value={Math.min(
                  100,
                  Math.round(
                    (((batchResult.successful_files || 0) +
                      (batchResult.duplicate_files || 0) +
                      (batchResult.failed_files || 0)) /
                      batchResult.total_files) *
                      100
                  )
                )}
                sx={{ height: 7, borderRadius: 4 }}
              />
            </Box>
          )}
          {results.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              Downloading and processing CVs in the background. You can monitor individual files live in CV Collection and Processing Activity.
            </Typography>
          ) : (
            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Filename</TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell>Details</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {results.map((r, i) => (
                    <TableRow key={`${r.filename}-${i}`}>
                      <TableCell>{r.filename}</TableCell>
                      <TableCell>
                        <StatusChip status={r.status} />
                      </TableCell>
                      <TableCell>
                        <Typography variant="caption" color={r.error ? 'error.main' : 'text.secondary'}>
                          {r.error ||
                            (r.is_duplicate
                              ? `Duplicate of ${r.duplicate_of}`
                              : 'Queued in unified processing pipeline')}
                        </Typography>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          )}
          {batchResult.source_metadata?.row_errors?.length > 0 && (
            <Alert severity="warning" sx={{ mt: 2 }}>
              {batchResult.source_metadata.row_errors.length} CSV row(s) encountered download or validation errors (e.g. Row{' '}
              {batchResult.source_metadata.row_errors[0].row}:{' '}
              {batchResult.source_metadata.row_errors[0].error}).
            </Alert>
          )}
        </Paper>
      )}
    </Stack>
  );
}
