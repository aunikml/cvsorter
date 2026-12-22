import { Link as RouterLink } from 'react-router-dom';
import { Box, Chip, Paper, Stack, Tooltip, Typography } from '@mui/material';
import OpenInNewOutlinedIcon from '@mui/icons-material/OpenInNewOutlined';

/**
 * Inline "Result Block" rendered inside the bot conversation stream.
 * Lists ranked candidates for a completed search turn; each row opens the
 * candidate's interactive CV + JD Fit on its own page.
 */
export default function InlineCandidateResults({ resultSet, workspaceId, backConvId }) {
  const rows = resultSet?.ranked_candidates || [];
  if (!rows.length) return null;

  const buildCvUrl = (row) => {
    const params = new URLSearchParams();
    if (resultSet.id) params.set('result_set_id', resultSet.id);
    if (backConvId) params.set('conv', backConvId);
    const query = params.toString();
    return `/workspaces/${workspaceId}/bot/cv/${row.candidate}${query ? `?${query}` : ''}`;
  };

  return (
    <Paper
      variant="outlined"
      sx={{
        borderRadius: 2.5,
        overflow: 'hidden',
        backgroundColor: '#FFFFFF',
      }}
    >
      <Box
        sx={{
          px: 1.75,
          py: 1.1,
          backgroundColor: '#F8F8F8',
          borderBottom: '1px solid #E8E8E8',
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 1,
        }}
      >
        <Box sx={{ minWidth: 0 }}>
          <Typography variant="subtitle2" sx={{ fontWeight: 700, color: 'text.primary' }} noWrap>
            {resultSet.label || 'Ranked Candidates'}
          </Typography>
          <Typography variant="caption" color="text.secondary" display="block">
            Top {rows.length} of {resultSet.total_candidates_evaluated} evaluated · click any candidate
            to open the CV page
          </Typography>
        </Box>
        <Chip
          size="small"
          variant="outlined"
          label={`${rows.length} candidates`}
          sx={{ fontWeight: 500 }}
        />
      </Box>

      <Box>
        {rows.map((row) => (
          <Box
            key={row.id}
            component={RouterLink}
            to={buildCvUrl(row)}
            sx={{
              display: 'flex',
              alignItems: 'center',
              gap: 1.25,
              px: 1.75,
              py: 1.1,
              textDecoration: 'none',
              color: 'inherit',
              borderBottom: '1px solid #E8E8E8',
              transition: 'background-color 0.15s ease',
              '&:last-of-type': { borderBottom: 'none' },
              '&:hover': {
                backgroundColor: '#F8F8F8',
                '& .cv-open-icon': { transform: 'translate(2px, -2px)' },
              },
            }}
          >
            <Typography
              variant="subtitle2"
              sx={{ fontWeight: 700, color: 'primary.dark', minWidth: 30, flexShrink: 0 }}
            >
              #{row.rank}
            </Typography>

            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Stack direction="row" spacing={0.75} alignItems="center" sx={{ minWidth: 0 }}>
                <Typography variant="subtitle2" sx={{ fontWeight: 700 }} noWrap>
                  {row.candidate_name}
                </Typography>
                {row.candidate_status === 'shortlisted' && (
                  <Chip
                    size="small"
                    label="Shortlisted"
                    color="success"
                    sx={{ height: 20, fontWeight: 700 }}
                  />
                )}
              </Stack>
              <Stack
                direction={{ xs: 'column', sm: 'row' }}
                spacing={{ xs: 0, sm: 1.25 }}
                sx={{ mt: 0.25, minWidth: 0 }}
              >
                {(row.strengths || [])[0] && (
                  <Typography
                    variant="caption"
                    color="success.main"
                    noWrap
                    title={row.strengths[0]}
                  >
                    + {row.strengths[0]}
                  </Typography>
                )}
                {(row.gaps || [])[0] && (
                  <Typography
                    variant="caption"
                    color="warning.main"
                    noWrap
                    title={row.gaps[0]}
                  >
                    - {row.gaps[0]}
                  </Typography>
                )}
              </Stack>
            </Box>

            <Chip
              size="small"
              label={`${row.overall_score}/100`}
              color={Number(row.overall_score) >= 75 ? 'success' : 'primary'}
              sx={{ fontWeight: 700, flexShrink: 0 }}
            />

            <Tooltip title="Open CV & JD Fit page">
              <Box
                component="span"
                className="cv-open-icon"
                sx={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  color: 'primary.main',
                  flexShrink: 0,
                  transition: 'transform 0.15s ease',
                }}
              >
                <OpenInNewOutlinedIcon fontSize="small" />
              </Box>
            </Tooltip>
          </Box>
        ))}
      </Box>
    </Paper>
  );
}
