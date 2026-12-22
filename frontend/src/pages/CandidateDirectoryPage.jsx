import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert,
  Box,
  Button,
  Chip,
  FormControl,
  Grid2 as Grid,
  InputAdornment,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Skeleton,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from '@mui/material';
import SearchOutlinedIcon from '@mui/icons-material/SearchOutlined';
import PeopleOutlineIcon from '@mui/icons-material/PeopleOutline';
import ArrowForwardOutlinedIcon from '@mui/icons-material/ArrowForwardOutlined';

import EmptyState from '../components/EmptyState';
import PageTransition from '../components/PageTransition';
import StatusChip from '../components/StatusChip';
import { candidateService } from '../services/api';

export default function CandidateDirectoryPage() {
  const navigate = useNavigate();
  const [candidates, setCandidates] = useState([]);
  const [selectedCandidate, setSelectedCandidate] = useState(null);
  const [search, setSearch] = useState('');
  const [processingStatus, setProcessingStatus] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadCandidates = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = {};
      if (search.trim()) params.search = search.trim();
      if (processingStatus) params.processing_status = processingStatus;
      const data = await candidateService.listCandidates(params);
      const list = Array.isArray(data) ? data : data.results || [];
      setCandidates(list);
      setSelectedCandidate((prev) =>
        list.find((c) => c.id === prev?.id) || list[0] || null
      );
    } catch (err) {
      setError(
        err?.response?.data?.detail || 'Unable to load candidate records from API.'
      );
      setCandidates([]);
      setSelectedCandidate(null);
    } finally {
      setLoading(false);
    }
  }, [search, processingStatus]);

  useEffect(() => {
    const handle = window.setTimeout(loadCandidates, 250);
    return () => window.clearTimeout(handle);
  }, [loadCandidates]);

  return (
    <PageTransition>
      <Stack spacing={3}>
        <Box>
          <Typography variant="h4">Candidate Directory</Typography>
          <Typography variant="body2" sx={{ mt: 0.5 }}>
            Browse extracted candidate records, filter by CV processing status, and inspect profiles.
          </Typography>
        </Box>

        <Paper sx={{ p: 2 }}>
          <Grid container spacing={2} alignItems="center">
            <Grid size={{ xs: 12, md: 7 }}>
              <TextField
                fullWidth
                size="small"
                placeholder="Search candidates by name, email, or location..."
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
                  value={processingStatus}
                  onChange={(e) => setProcessingStatus(e.target.value)}
                >
                  <MenuItem value="">All Statuses</MenuItem>
                  <MenuItem value="completed">Processed</MenuItem>
                  <MenuItem value="queued">Queued</MenuItem>
                  <MenuItem value="processing">Processing</MenuItem>
                  <MenuItem value="pending">Pending</MenuItem>
                  <MenuItem value="failed">Failed</MenuItem>
                </Select>
              </FormControl>
            </Grid>
            <Grid size={{ xs: 12, sm: 6, md: 2 }}>
              <Button
                fullWidth
                variant="outlined"
                onClick={() => {
                  setSearch('');
                  setProcessingStatus('');
                }}
              >
                Reset
              </Button>
            </Grid>
          </Grid>
        </Paper>

        {error && (
          <Alert severity="info" variant="outlined">
            {error}
          </Alert>
        )}

        {loading ? (
          <Skeleton variant="rounded" height={260} />
        ) : candidates.length === 0 ? (
          <EmptyState
            icon={<PeopleOutlineIcon fontSize="medium" />}
            title="No candidates found"
            description={
              search || processingStatus
                ? 'No candidate records match your current search or filter criteria.'
                : 'Upload CV documents to automatically create and organize candidate profiles.'
            }
            actionLabel="Upload CVs"
            onAction={() => navigate('/upload')}
          />
        ) : (
          <Grid container spacing={2.5}>
            <Grid size={{ xs: 12, lg: 8 }}>
              <TableContainer component={Paper}>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Candidate</TableCell>
                      <TableCell>Email</TableCell>
                      <TableCell align="center">CVs</TableCell>
                      <TableCell>Document Status</TableCell>
                      <TableCell align="right">Profile</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {candidates.map((cand) => (
                      <TableRow
                        key={cand.id}
                        hover
                        selected={selectedCandidate?.id === cand.id}
                        onClick={() => setSelectedCandidate(cand)}
                        sx={{ cursor: 'pointer' }}
                      >
                        <TableCell sx={{ fontWeight: 500 }}>{cand.full_name}</TableCell>
                        <TableCell>{cand.email || '—'}</TableCell>
                        <TableCell align="center">{cand.document_count ?? 0}</TableCell>
                        <TableCell>
                          <StatusChip
                            status={cand.latest_processing_status || cand.status}
                          />
                        </TableCell>
                        <TableCell align="right">
                          <Button
                            size="small"
                            endIcon={<ArrowForwardOutlinedIcon fontSize="small" />}
                            onClick={(e) => {
                              e.stopPropagation();
                              navigate(`/candidates/${cand.id}`);
                            }}
                          >
                            View
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            </Grid>

            <Grid size={{ xs: 12, lg: 4 }}>
              {selectedCandidate && (
                <Paper sx={{ p: 2.5 }}>
                  <Stack spacing={1.5}>
                    <Stack direction="row" justifyContent="space-between" alignItems="center">
                      <Typography variant="h6">{selectedCandidate.full_name}</Typography>
                      <StatusChip status={selectedCandidate.status} />
                    </Stack>
                    <Typography variant="body2">
                      {selectedCandidate.email || 'No email extracted'}
                    </Typography>
                    {selectedCandidate.phone && (
                      <Typography variant="body2">{selectedCandidate.phone}</Typography>
                    )}
                    {selectedCandidate.location && (
                      <Typography variant="body2">{selectedCandidate.location}</Typography>
                    )}
                    <Typography variant="subtitle2" sx={{ pt: 1 }}>
                      Summary Preview
                    </Typography>
                    <Typography variant="body2">
                      {selectedCandidate.professional_summary ||
                        'No professional summary extracted yet.'}
                    </Typography>
                    {selectedCandidate.technical_skills?.length > 0 && (
                      <>
                        <Typography variant="subtitle2" sx={{ pt: 1 }}>
                          Skills Preview
                        </Typography>
                        <Stack direction="row" flexWrap="wrap" gap={0.75}>
                          {selectedCandidate.technical_skills.map((skill) => (
                            <Chip key={skill} label={skill} size="small" />
                          ))}
                        </Stack>
                      </>
                    )}
                    <Button
                      variant="contained"
                      sx={{ mt: 1 }}
                      onClick={() => navigate(`/candidates/${selectedCandidate.id}`)}
                    >
                      Open Full Profile
                    </Button>
                  </Stack>
                </Paper>
              )}
            </Grid>
          </Grid>
        )}
      </Stack>
    </PageTransition>
  );
}
