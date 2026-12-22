import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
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
  Tab,
  Tabs,
  TextField,
  Typography,
} from '@mui/material';
import ArrowBackOutlinedIcon from '@mui/icons-material/ArrowBackOutlined';
import DownloadOutlinedIcon from '@mui/icons-material/DownloadOutlined';
import ReplayOutlinedIcon from '@mui/icons-material/ReplayOutlined';
import AutorenewOutlinedIcon from '@mui/icons-material/AutorenewOutlined';

import PageTransition from '../components/PageTransition';
import StatusChip from '../components/StatusChip';
import { useAuth } from '../context/AuthContext';
import { documentService } from '../services/api';

export default function DocumentDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { can } = useAuth();
  const canEdit = can('cv:edit');
  const [doc, setDoc] = useState(null);
  const [activeTab, setActiveTab] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const [form, setForm] = useState({
    full_name: '',
    email: '',
    phone: '',
    location: '',
    professional_summary: '',
  });

  const loadDocument = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await documentService.getDocument(id);
      setDoc(data);
      const c = data.candidate_details || {};
      setForm({
        full_name: c.full_name || data.candidate_name || '',
        email: c.email || data.candidate_email || '',
        phone: c.phone || data.candidate_phone || '',
        location: c.location || '',
        professional_summary: c.professional_summary || '',
      });
    } catch (err) {
      setError(err?.response?.data?.detail || 'Unable to load CV document details.');
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadDocument();
  }, [loadDocument]);

  const handleSaveCandidate = async (e) => {
    e.preventDefault();
    setSaving(true);
    setMessage('');
    setError('');
    try {
      await documentService.updateDocument(id, form);
      setMessage('Candidate information updated.');
      await loadDocument();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to update candidate information.');
    } finally {
      setSaving(false);
    }
  };

  const handleReplaceFile = async (file) => {
    if (!file) return;
    setSaving(true);
    setMessage('');
    setError('');
    try {
      await documentService.replaceDocumentFile(id, file);
      setMessage('CV file replaced and re-queued for processing.');
      await loadDocument();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to replace CV file.');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <Stack spacing={2}>
        <Skeleton variant="rounded" height={100} />
        <Skeleton variant="rounded" height={340} />
      </Stack>
    );
  }

  if (!doc) {
    return (
      <Stack spacing={2}>
        <Button startIcon={<ArrowBackOutlinedIcon />} onClick={() => navigate(-1)}>
          Back
        </Button>
        <Alert severity="error">{error || 'Document not found.'}</Alert>
      </Stack>
    );
  }

  const emb = doc.embedding_summary || {};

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
            <Button
              size="small"
              startIcon={<ArrowBackOutlinedIcon />}
              onClick={() =>
                doc.workspace ? navigate(`/workspaces/${doc.workspace}`) : navigate(-1)
              }
              sx={{ pl: 0, mb: 0.5 }}
            >
              {doc.workspace_name || 'Back'}
            </Button>
            <Stack direction="row" spacing={1.5} alignItems="center">
              <Typography variant="h4">{doc.original_filename}</Typography>
              <StatusChip status={doc.processing_status} />
            </Stack>
            <Typography variant="body2" sx={{ mt: 0.5 }}>
              Version {doc.version} • Source: {doc.source_type} • SHA-256:{' '}
              {String(doc.file_hash).slice(0, 16)}...
            </Typography>
          </Box>

          <Stack direction="row" spacing={1.5}>
            {canEdit && (
              <Button
                variant="outlined"
                startIcon={<ReplayOutlinedIcon />}
                onClick={async () => {
                  await documentService.retryDocument(id);
                  setMessage('Retry queued.');
                  loadDocument();
                }}
              >
                Retry
              </Button>
            )}
            {canEdit && (
              <Button
                variant="outlined"
                startIcon={<AutorenewOutlinedIcon />}
                onClick={async () => {
                  await documentService.reprocessDocument(id);
                  setMessage('Full reprocess & vectorization queued.');
                  loadDocument();
                }}
              >
                Reprocess
              </Button>
            )}
            <Button
              variant="contained"
              startIcon={<DownloadOutlinedIcon />}
              onClick={() => documentService.downloadDocument(id, doc.original_filename)}
            >
              Download Original
            </Button>
          </Stack>
        </Stack>

        {message && <Alert severity="success">{message}</Alert>}
        {error && <Alert severity="error">{error}</Alert>}

        <Paper sx={{ px: 2 }}>
          <Tabs
            value={activeTab}
            onChange={(_, val) => setActiveTab(val)}
            variant="scrollable"
            scrollButtons="auto"
          >
            <Tab label="Candidate Information" />
            <Tab label="Original CV" />
            <Tab label="Markdown Preview" />
            <Tab label="Processing Details" />
            <Tab label="Embedding Information" />
          </Tabs>
        </Paper>

        {/* TAB 0: CANDIDATE INFORMATION */}
        {activeTab === 0 && (
          <Paper sx={{ p: 3 }}>
            {doc.candidate_details?.ambiguous_name_match && (
              <Alert severity="warning" sx={{ mb: 2.5 }}>
                Another candidate in the database shares this full name with a different or missing email. Please verify whether records belong to the same individual.
              </Alert>
            )}
            <form onSubmit={handleSaveCandidate}>
              <Grid container spacing={2.5}>
                <Grid size={{ xs: 12, md: 6 }}>
                  <TextField
                    label="Full Name"
                    value={form.full_name}
                    onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                    fullWidth
                  />
                </Grid>
                <Grid size={{ xs: 12, md: 6 }}>
                  <TextField
                    label="Email"
                    type="email"
                    value={form.email}
                    onChange={(e) => setForm({ ...form, email: e.target.value })}
                    fullWidth
                  />
                </Grid>
                <Grid size={{ xs: 12, md: 6 }}>
                  <TextField
                    label="Phone"
                    value={form.phone}
                    onChange={(e) => setForm({ ...form, phone: e.target.value })}
                    fullWidth
                  />
                </Grid>
                <Grid size={{ xs: 12, md: 6 }}>
                  <TextField
                    label="Location"
                    value={form.location}
                    onChange={(e) => setForm({ ...form, location: e.target.value })}
                    fullWidth
                  />
                </Grid>
                <Grid size={{ xs: 12 }}>
                  <TextField
                    label="Professional Summary"
                    multiline
                    minRows={3}
                    value={form.professional_summary}
                    onChange={(e) =>
                      setForm({ ...form, professional_summary: e.target.value })
                    }
                    disabled={!canEdit}
                    fullWidth
                  />
                </Grid>
              </Grid>
              {canEdit && (
                <Button type="submit" variant="contained" disabled={saving} sx={{ mt: 2.5 }}>
                  {saving ? 'Saving...' : 'Save Candidate Information'}
                </Button>
              )}
            </form>
          </Paper>
        )}

        {/* TAB 1: ORIGINAL CV */}
        {activeTab === 1 && (
          <Paper sx={{ p: 3 }}>
            <Stack spacing={2}>
              <Typography variant="h6">Original Document Metadata</Typography>
              <Typography variant="body2">
                <strong>Filename:</strong> {doc.original_filename}
              </Typography>
              <Typography variant="body2">
                <strong>Type / MIME:</strong> {doc.file_type.toUpperCase()} ({doc.mime_type})
              </Typography>
              <Typography variant="body2">
                <strong>File Size:</strong> {(doc.file_size / 1024).toFixed(1)} KB
              </Typography>
              <Typography variant="body2">
                <strong>SHA-256 Hash:</strong> <code>{doc.file_hash}</code>
              </Typography>
              {doc.source_url && (
                <Typography variant="body2">
                  <strong>Source URL:</strong> {doc.source_url}
                </Typography>
              )}
              <Divider />
              <Stack direction="row" spacing={2}>
                <Button
                  variant="contained"
                  startIcon={<DownloadOutlinedIcon />}
                  onClick={() => documentService.downloadDocument(id, doc.original_filename)}
                >
                  Download Original File
                </Button>
                {canEdit && (
                  <Button variant="outlined" component="label" disabled={saving}>
                    Replace CV File
                    <input
                      type="file"
                      hidden
                      accept=".pdf,.docx"
                      onChange={(e) => {
                        if (e.target.files?.[0]) handleReplaceFile(e.target.files[0]);
                        e.target.value = '';
                      }}
                    />
                  </Button>
                )}
              </Stack>
            </Stack>
          </Paper>
        )}

        {/* TAB 2: MARKDOWN PREVIEW */}
        {activeTab === 2 && (
          <Paper sx={{ p: 3 }}>
            <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
              <Box>
                <Typography variant="h6">Extracted Markdown Preview</Typography>
                {doc.latest_content && (
                  <Typography variant="caption" color="text.secondary">
                    Extracted {doc.latest_content.page_count} page(s) via{' '}
                    {doc.latest_content.extraction_method}
                  </Typography>
                )}
              </Box>
              <StatusChip status={doc.markdown_status} />
            </Stack>
            <Box
              component="pre"
              sx={{
                p: 2.5,
                borderRadius: 2,
                backgroundColor: '#F8F8F8',
                border: '1px solid #E8E8E8',
                whiteSpace: 'pre-wrap',
                wordBreak: 'break-word',
                fontFamily: '"JetBrains Mono", Consolas, monospace',
                fontSize: '0.85rem',
                lineHeight: 1.6,
                maxHeight: 560,
                overflowY: 'auto',
                m: 0,
              }}
            >
              {doc.latest_content?.markdown_content ||
                'Markdown content has not been generated yet.'}
            </Box>
          </Paper>
        )}

        {/* TAB 3: PROCESSING DETAILS */}
        {activeTab === 3 && (
          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" sx={{ mb: 2 }}>
              Pipeline Execution Logs
            </Typography>
            {doc.processing_error && (
              <Alert severity="error" sx={{ mb: 2 }}>
                {doc.processing_error}
              </Alert>
            )}
            <Stack spacing={1.25}>
              {(doc.processing_logs || []).map((log) => (
                <Box
                  key={log.id}
                  sx={{
                    p: 1.5,
                    borderRadius: 2,
                    border: '1px solid #E8E8E8',
                    backgroundColor: '#F8F8F8',
                  }}
                >
                  <Stack direction="row" justifyContent="space-between" alignItems="center">
                    <Typography variant="subtitle2" sx={{ color: 'text.primary' }}>
                      {log.step}
                    </Typography>
                    <StatusChip status={log.status} />
                  </Stack>
                  <Typography variant="body2" sx={{ mt: 0.5 }}>
                    {log.message}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    {new Date(log.created_at).toLocaleString()}
                  </Typography>
                </Box>
              ))}
            </Stack>
          </Paper>
        )}

        {/* TAB 4: EMBEDDING INFORMATION */}
        {activeTab === 4 && (
          <Paper sx={{ p: 3 }}>
            <Stack spacing={2.5}>
              <Stack direction="row" justifyContent="space-between" alignItems="center">
                <Typography variant="h6">Vector Embedding Metadata</Typography>
                <StatusChip status={emb.vectorization_status} />
              </Stack>

              <Grid container spacing={2}>
                <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                  <Typography variant="caption" color="text.secondary">
                    Embedding Model
                  </Typography>
                  <Typography variant="subtitle1" sx={{ fontWeight: 500 }}>
                    {emb.embedding_model || '—'}
                  </Typography>
                </Grid>
                <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                  <Typography variant="caption" color="text.secondary">
                    Dimensions
                  </Typography>
                  <Typography variant="subtitle1" sx={{ fontWeight: 500 }}>
                    {emb.embedding_dimensions || '—'}
                  </Typography>
                </Grid>
                <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                  <Typography variant="caption" color="text.secondary">
                    Total Chunks
                  </Typography>
                  <Typography variant="subtitle1" sx={{ fontWeight: 500 }}>
                    {emb.chunk_count ?? 0}
                  </Typography>
                </Grid>
                <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                  <Typography variant="caption" color="text.secondary">
                    Vectorized Chunks (pgvector)
                  </Typography>
                  <Typography variant="subtitle1" sx={{ fontWeight: 500 }}>
                    {emb.vectorized_chunks ?? 0}
                  </Typography>
                </Grid>
              </Grid>

              <Divider />
              <Typography variant="subtitle2">Section Chunks</Typography>
              {(emb.chunks || []).length === 0 ? (
                <Typography variant="body2">No chunks generated yet.</Typography>
              ) : (
                <Stack spacing={1.25}>
                  {emb.chunks.map((chunk) => (
                    <Box
                      key={chunk.id}
                      sx={{
                        p: 1.5,
                        borderRadius: 2,
                        border: '1px solid #E8E8E8',
                        backgroundColor: '#F8F8F8',
                      }}
                    >
                      <Stack direction="row" justifyContent="space-between" alignItems="center">
                        <Typography variant="subtitle2" sx={{ color: 'text.primary' }}>
                          Chunk #{chunk.chunk_index + 1} — {chunk.section_name || 'General'}
                        </Typography>
                        <Chip
                          size="small"
                          label={chunk.has_vector ? 'Vector Stored' : 'Awaiting Vector'}
                          color={chunk.has_vector ? 'success' : 'warning'}
                          variant="outlined"
                        />
                      </Stack>
                      <Typography variant="body2" sx={{ mt: 0.75 }}>
                        {chunk.content_preview}
                        {chunk.content_preview?.length >= 280 ? '...' : ''}
                      </Typography>
                    </Box>
                  ))}
                </Stack>
              )}
            </Stack>
          </Paper>
        )}
      </Stack>
    </PageTransition>
  );
}
