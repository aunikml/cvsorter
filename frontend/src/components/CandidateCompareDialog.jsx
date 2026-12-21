import {
  Alert,
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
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
import FormattedMarkdownText from './FormattedMarkdownText';

export default function CandidateCompareDialog({ open, onClose, comparison }) {
  if (!comparison) return null;
  const candidates = comparison.candidates || [];
  const criterionNames =
    candidates[0]?.criterion_scores?.map((c) => c.name) || [];

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="lg">
      <DialogTitle>Side-by-Side Candidate Comparison</DialogTitle>
      <DialogContent dividers>
        <Stack spacing={3}>
          {comparison.summary && (
            <Alert severity="info" variant="outlined">
              <FormattedMarkdownText content={comparison.summary} />
            </Alert>
          )}

          <TableContainer component={Paper} variant="outlined">
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Dimension</TableCell>
                  {candidates.map((c) => (
                    <TableCell key={c.candidate_id}>
                      <strong>#{c.rank} {c.candidate_name}</strong>
                    </TableCell>
                  ))}
                </TableRow>
              </TableHead>
              <TableBody>
                <TableRow>
                  <TableCell><strong>Overall Score</strong></TableCell>
                  {candidates.map((c) => (
                    <TableCell key={c.candidate_id}>
                      <Chip
                        size="small"
                        color={c.overall_score >= 75 ? 'success' : 'primary'}
                        label={`${c.overall_score}/100`}
                      />
                    </TableCell>
                  ))}
                </TableRow>
                <TableRow>
                  <TableCell>Experience</TableCell>
                  {candidates.map((c) => (
                    <TableCell key={c.candidate_id}>
                      {c.estimated_experience_years != null
                        ? `${c.estimated_experience_years} yrs`
                        : 'Requires verification'}
                    </TableCell>
                  ))}
                </TableRow>
                <TableRow>
                  <TableCell>Qualifications</TableCell>
                  {candidates.map((c) => (
                    <TableCell key={c.candidate_id}>
                      {c.relevant_qualifications || '—'}
                    </TableCell>
                  ))}
                </TableRow>
                {criterionNames.map((cname) => (
                  <TableRow key={cname}>
                    <TableCell>{cname}</TableCell>
                    {candidates.map((c) => {
                      const match = (c.criterion_scores || []).find(
                        (s) => s.name === cname
                      );
                      return (
                        <TableCell key={c.candidate_id}>
                          {match ? `${match.score}/100 (${match.assessment})` : '—'}
                        </TableCell>
                      );
                    })}
                  </TableRow>
                ))}
                <TableRow>
                  <TableCell>Strengths</TableCell>
                  {candidates.map((c) => (
                    <TableCell key={c.candidate_id}>
                      {(c.strengths || []).slice(0, 3).map((s, i) => (
                        <Box key={i} sx={{ fontSize: '0.78rem', mb: 0.4 }}>
                          • {s}
                        </Box>
                      ))}
                    </TableCell>
                  ))}
                </TableRow>
                <TableRow>
                  <TableCell>Gaps / Verification</TableCell>
                  {candidates.map((c) => (
                    <TableCell key={c.candidate_id}>
                      {(c.gaps || []).slice(0, 3).map((g, i) => (
                        <Box key={i} sx={{ fontSize: '0.78rem', mb: 0.4 }}>
                          • {g}
                        </Box>
                      ))}
                    </TableCell>
                  ))}
                </TableRow>
              </TableBody>
            </Table>
          </TableContainer>
        </Stack>
      </DialogContent>
      <DialogActions sx={{ px: 3, py: 2 }}>
        <Button variant="contained" onClick={onClose}>
          Close
        </Button>
      </DialogActions>
    </Dialog>
  );
}
