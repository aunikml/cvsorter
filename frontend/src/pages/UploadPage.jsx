import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  IconButton,
  LinearProgress,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from '@mui/material';
import CloudUploadOutlinedIcon from '@mui/icons-material/CloudUploadOutlined';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import RefreshOutlinedIcon from '@mui/icons-material/RefreshOutlined';

import PageTransition from '../components/PageTransition';
import StatusChip from '../components/StatusChip';
import { documentService } from '../services/api';

const ACCEPTED_EXTENSIONS = ['.pdf', '.docx'];
const TERMINAL_STATUSES = new Set(['completed', 'failed', 'duplicate', 'rejected']);

export default function UploadPage() {
  const inputRef = useRef(null);
  const [selectedFiles, setSelectedFiles] = useState([]);
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [batchInfo, setBatchInfo] = useState(null);
  const [fileResults, setFileResults] = useState([]);
  const [error, setError] = useState('');

  const addFiles = useCallback((incoming) => {
    const validAndFlagged = Array.from(incoming).map((file) => {
      const lower = file.name.toLowerCase();
      const validExt = ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext));
      return {
        file,
        name: file.name,
        size: file.size,
        clientError: validExt ? null : 'Unsupported file type (PDF or DOCX only).',
      };
    });
    setSelectedFiles((prev) => [...prev, ...validAndFlagged]);
    setError('');
  }, []);

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    if (event.dataTransfer.files?.length) {
      addFiles(event.dataTransfer.files);
    }
  };

  const handleRemoveFile = (index) => {
    setSelectedFiles((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleUpload = async () => {
    if (selectedFiles.length === 0) return;
    setUploading(true);
    setUploadProgress(0);
    setError('');

    try {
      const filesToSend = selectedFiles.map((entry) => entry.file);
      const response = await documentService.uploadBulk(filesToSend, (evt) => {
        if (evt.total) {
          setUploadProgress(Math.round((evt.loaded * 100) / evt.total));
        }
      });
      setBatchInfo(response.batch);
      setFileResults(response.results || []);
      setSelectedFiles([]);
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          'Upload failed. Please verify backend connectivity and file constraints.'
      );
    } finally {
      setUploading(false);
    }
  };

  const pollStatuses = useCallback(async () => {
    const activeIds = fileResults
      .filter((r) => r.document_id && !TERMINAL_STATUSES.has(r.status))
      .map((r) => r.document_id);

    if (activeIds.length === 0) return;

    const updates = await Promise.allSettled(
      activeIds.map((id) => documentService.getDocumentStatus(id))
    );

    const statusById = new Map();
    updates.forEach((res) => {
      if (res.status === 'fulfilled') {
        statusById.set(res.value.id, res.value);
      }
    });

    if (statusById.size > 0) {
      setFileResults((prev) =>
        prev.map((item) => {
          const updated = statusById.get(item.document_id);
          if (!updated) return item;
          return {
            ...item,
            status: updated.processing_status,
            error: updated.error_message || item.error,
          };
        })
      );
    }
  }, [fileResults]);

  useEffect(() => {
    const hasActive = fileResults.some(
      (r) => r.document_id && !TERMINAL_STATUSES.has(r.status)
    );
    if (!hasActive) return undefined;

    const timer = window.setInterval(pollStatuses, 2500);
    return () => window.clearInterval(timer);
  }, [fileResults, pollStatuses]);

  return (
    <PageTransition>
      <Stack spacing={3}>
        <Box>
          <Typography variant="h4">Bulk CV Upload</Typography>
          <Typography variant="body2" sx={{ mt: 0.5 }}>
            Upload PDF and DOCX resumes individually or in batches. Files are validated, hashed with SHA-256 for duplicate detection, and processed asynchronously.
          </Typography>
        </Box>

        {error && <Alert severity="error">{error}</Alert>}

        <Paper
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          onClick={() => inputRef.current?.click()}
          sx={{
            p: 5,
            textAlign: 'center',
            cursor: 'pointer',
            borderStyle: 'dashed',
            borderWidth: 2,
            borderColor: isDragging ? 'primary.main' : '#ADAFB2',
            backgroundColor: isDragging ? 'rgba(255, 81, 0, 0.05)' : '#FFFFFF',
            transition: 'border-color 0.2s ease, background-color 0.2s ease',
          }}
        >
          <input
            ref={inputRef}
            type="file"
            hidden
            multiple
            accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            onChange={(e) => {
              if (e.target.files?.length) addFiles(e.target.files);
              e.target.value = '';
            }}
          />
          <CloudUploadOutlinedIcon sx={{ fontSize: 42, color: 'primary.main', mb: 1 }} />
          <Typography variant="h6">Drag and drop CV files here</Typography>
          <Typography variant="body2" sx={{ mt: 0.5 }}>
            or click to browse multiple PDF and DOCX files from your computer
          </Typography>
        </Paper>

        {selectedFiles.length > 0 && (
          <Paper sx={{ p: 2.5 }}>
            <Stack
              direction={{ xs: 'column', sm: 'row' }}
              justifyContent="space-between"
              alignItems={{ xs: 'flex-start', sm: 'center' }}
              spacing={1.5}
              sx={{ mb: 2 }}
            >
              <Typography variant="h6">
                Ready to Upload ({selectedFiles.length} file{selectedFiles.length === 1 ? '' : 's'})
              </Typography>
              <Stack direction="row" spacing={1.5}>
                <Button
                  variant="outlined"
                  onClick={() => setSelectedFiles([])}
                  disabled={uploading}
                >
                  Clear All
                </Button>
                <Button
                  variant="contained"
                  onClick={handleUpload}
                  disabled={uploading}
                >
                  {uploading ? 'Uploading...' : 'Start Bulk Upload'}
                </Button>
              </Stack>
            </Stack>

            {uploading && (
              <Box sx={{ mb: 2 }}>
                <LinearProgress variant="determinate" value={uploadProgress} />
                <Typography variant="caption" color="text.secondary" sx={{ mt: 0.5, display: 'block' }}>
                  Uploading batch: {uploadProgress}%
                </Typography>
              </Box>
            )}

            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Filename</TableCell>
                    <TableCell align="right">Size</TableCell>
                    <TableCell>Pre-Check</TableCell>
                    <TableCell align="right">Remove</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {selectedFiles.map((entry, idx) => (
                    <TableRow key={`${entry.name}-${idx}`}>
                      <TableCell>{entry.name}</TableCell>
                      <TableCell align="right">
                        {(entry.size / 1024).toFixed(1)} KB
                      </TableCell>
                      <TableCell>
                        {entry.clientError ? (
                          <Typography variant="caption" color="error.main">
                            {entry.clientError}
                          </Typography>
                        ) : (
                          <Typography variant="caption" color="success.main">
                            Valid format
                          </Typography>
                        )}
                      </TableCell>
                      <TableCell align="right">
                        <IconButton
                          size="small"
                          onClick={() => handleRemoveFile(idx)}
                          disabled={uploading}
                          aria-label={`Remove ${entry.name}`}
                        >
                          <DeleteOutlineIcon fontSize="small" />
                        </IconButton>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>
        )}

        {batchInfo && (
          <Paper sx={{ p: 2.5 }}>
            <Stack
              direction={{ xs: 'column', sm: 'row' }}
              justifyContent="space-between"
              alignItems={{ xs: 'flex-start', sm: 'center' }}
              spacing={1.5}
              sx={{ mb: 2 }}
            >
              <Box>
                <Typography variant="h6">Batch Processing Status</Typography>
                <Typography variant="caption" color="text.secondary">
                  Batch ID: {batchInfo.id} • Total: {batchInfo.total_files} • Accepted:{' '}
                  {batchInfo.accepted_files} • Duplicates: {batchInfo.duplicate_files} • Rejected:{' '}
                  {batchInfo.rejected_files}
                </Typography>
              </Box>
              <Button
                size="small"
                variant="outlined"
                startIcon={<RefreshOutlinedIcon />}
                onClick={pollStatuses}
              >
                Refresh Status
              </Button>
            </Stack>

            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Filename</TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell>Details / Errors</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {fileResults.map((res, idx) => (
                    <TableRow key={`${res.filename}-${idx}`}>
                      <TableCell>{res.filename}</TableCell>
                      <TableCell>
                        <StatusChip status={res.status} />
                      </TableCell>
                      <TableCell>
                        <Typography
                          variant="caption"
                          color={res.error ? 'error.main' : 'text.secondary'}
                        >
                          {res.error ||
                            (res.is_duplicate
                              ? `Duplicate of ${res.duplicate_of}`
                              : 'Validated and queued for extraction')}
                        </Typography>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>
        )}
      </Stack>
    </PageTransition>
  );
}
