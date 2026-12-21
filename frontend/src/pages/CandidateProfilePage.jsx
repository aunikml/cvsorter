import { useEffect, useState } from 'react';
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
  Typography,
} from '@mui/material';
import ArrowBackOutlinedIcon from '@mui/icons-material/ArrowBackOutlined';
import DownloadOutlinedIcon from '@mui/icons-material/DownloadOutlined';

import PageTransition from '../components/PageTransition';
import StatusChip from '../components/StatusChip';
import { candidateService, documentService } from '../services/api';

export default function CandidateProfilePage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [candidate, setCandidate] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [selectedDocIndex, setSelectedDocIndex] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    async function loadProfile() {
      setLoading(true);
      setError('');
      try {
        const [candData, docsData] = await Promise.all([
          candidateService.getCandidate(id),
          candidateService.getCandidateDocuments(id),
        ]);
        if (!active) return;
        setCandidate(candData);
        const docList = Array.isArray(docsData) ? docsData : docsData.results || [];
        setDocuments(docList);
      } catch (err) {
        if (!active) return;
        setError(
          err?.response?.data?.detail || 'Failed to load candidate profile details.'
        );
      } finally {
        if (active) setLoading(false);
      }
    }
    loadProfile();
    return () => {
      active = false;
    };
  }, [id]);

  if (loading) {
    return (
      <Stack spacing={2}>
        <Skeleton variant="rounded" height={120} />
        <Skeleton variant="rounded" height={320} />
      </Stack>
    );
  }

  if (error || !candidate) {
    return (
      <Stack spacing={2}>
        <Button
          startIcon={<ArrowBackOutlinedIcon />}
          onClick={() => navigate('/candidates')}
          sx={{ alignSelf: 'flex-start' }}
        >
          Back to Directory
        </Button>
        <Alert severity="error">{error || 'Candidate not found.'}</Alert>
      </Stack>
    );
  }

  const profile = candidate.latest_profile || {};
  const activeDoc = documents[selectedDocIndex] || null;

  return (
    <PageTransition>
      <Stack spacing={3}>
        <Button
          startIcon={<ArrowBackOutlinedIcon />}
          onClick={() => navigate('/candidates')}
          sx={{ alignSelf: 'flex-start' }}
        >
          Back to Candidate Directory
        </Button>

        <Paper sx={{ p: 3 }}>
          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            justifyContent="space-between"
            alignItems={{ xs: 'flex-start', sm: 'center' }}
            spacing={2}
          >
            <Box>
              <Stack direction="row" spacing={1.5} alignItems="center">
                <Typography variant="h4">{candidate.full_name}</Typography>
                <StatusChip status={candidate.status} />
              </Stack>
              <Typography variant="body2" sx={{ mt: 0.75 }}>
                {[candidate.email, candidate.phone, candidate.location]
                  .filter(Boolean)
                  .join(' • ') || 'Contact metadata pending extraction'}
              </Typography>
            </Box>
            <Typography variant="subtitle2">
              {candidate.document_count} Linked Document{candidate.document_count === 1 ? '' : 's'}
            </Typography>
          </Stack>

          <Divider sx={{ my: 2.5 }} />

          <Typography variant="subtitle2" sx={{ mb: 0.75 }}>
            Professional Summary
          </Typography>
          <Typography variant="body1">
            {candidate.professional_summary || 'No professional summary extracted yet.'}
          </Typography>
        </Paper>

        <Grid container spacing={2.5}>
          <Grid size={{ xs: 12, md: 4 }}>
            <Stack spacing={2.5}>
              <Paper sx={{ p: 2.5 }}>
                <Typography variant="h6" sx={{ mb: 1.5 }}>
                  Technical Skills
                </Typography>
                {profile.technical_skills?.length ? (
                  <Stack direction="row" flexWrap="wrap" gap={0.75}>
                    {profile.technical_skills.map((skill, idx) => (
                      <Chip key={`${skill}-${idx}`} label={skill} size="small" />
                    ))}
                  </Stack>
                ) : (
                  <Typography variant="body2">No skills extracted yet.</Typography>
                )}
              </Paper>

              <Paper sx={{ p: 2.5 }}>
                <Typography variant="h6" sx={{ mb: 1.5 }}>
                  Education
                </Typography>
                {profile.education?.length ? (
                  <Stack spacing={1}>
                    {profile.education.map((item, idx) => (
                      <Typography key={idx} variant="body2">
                        • {typeof item === 'string' ? item : JSON.stringify(item)}
                      </Typography>
                    ))}
                  </Stack>
                ) : (
                  <Typography variant="body2">No education entries extracted yet.</Typography>
                )}
              </Paper>

              <Paper sx={{ p: 2.5 }}>
                <Typography variant="h6" sx={{ mb: 1.5 }}>
                  Employment History
                </Typography>
                {profile.professional_experience?.length ? (
                  <Stack spacing={1}>
                    {profile.professional_experience.map((item, idx) => (
                      <Typography key={idx} variant="body2">
                        • {typeof item === 'string' ? item : JSON.stringify(item)}
                      </Typography>
                    ))}
                  </Stack>
                ) : (
                  <Typography variant="body2">No employment history extracted yet.</Typography>
                )}
              </Paper>
            </Stack>
          </Grid>

          <Grid size={{ xs: 12, md: 8 }}>
            <Paper sx={{ p: 2.5 }}>
              <Typography variant="h6" sx={{ mb: 1.5 }}>
                Uploaded CV Documents & Extracted Markdown
              </Typography>

              {documents.length === 0 ? (
                <Typography variant="body2">No CV documents linked to this candidate.</Typography>
              ) : (
                <>
                  <Tabs
                    value={selectedDocIndex}
                    onChange={(_, val) => setSelectedDocIndex(val)}
                    variant="scrollable"
                    scrollButtons="auto"
                    sx={{ borderBottom: '1px solid #E2E8F0', mb: 2 }}
                  >
                    {documents.map((doc) => (
                      <Tab
                        key={doc.id}
                        label={`${doc.original_filename} (v${doc.version})`}
                      />
                    ))}
                  </Tabs>

                  {activeDoc && (
                    <Stack spacing={2}>
                      <Stack
                        direction={{ xs: 'column', sm: 'row' }}
                        justifyContent="space-between"
                        alignItems={{ xs: 'flex-start', sm: 'center' }}
                        spacing={1.5}
                      >
                        <Stack direction="row" spacing={1} alignItems="center">
                          <StatusChip status={activeDoc.processing_status} />
                          <Typography variant="caption" color="text.secondary">
                            SHA-256: {String(activeDoc.file_hash).slice(0, 16)}... •{' '}
                            {activeDoc.chunk_count ?? 0} chunks
                          </Typography>
                        </Stack>
                        <Button
                          size="small"
                          variant="outlined"
                          startIcon={<DownloadOutlinedIcon />}
                          onClick={() =>
                            documentService.downloadDocument(
                              activeDoc.id,
                              activeDoc.original_filename
                            )
                          }
                        >
                          Download Original
                        </Button>
                      </Stack>

                      <Box
                        component="pre"
                        sx={{
                          p: 2,
                          borderRadius: 2,
                          backgroundColor: '#F8FAFC',
                          border: '1px solid #E2E8F0',
                          whiteSpace: 'pre-wrap',
                          wordBreak: 'break-word',
                          fontFamily: '"JetBrains Mono", Consolas, monospace',
                          fontSize: '0.825rem',
                          lineHeight: 1.6,
                          maxHeight: 520,
                          overflowY: 'auto',
                          m: 0,
                        }}
                      >
                        {activeDoc.latest_content?.markdown_content ||
                          'Extracted Markdown is not available yet for this document.'}
                      </Box>
                    </Stack>
                  )}
                </>
              )}
            </Paper>
          </Grid>
        </Grid>
      </Stack>
    </PageTransition>
  );
}
