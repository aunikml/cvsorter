import {
  Box,
  Button,
  Chip,
  CircularProgress,
  Collapse,
  Grid2 as Grid,
  LinearProgress,
  Paper,
  Stack,
  Typography,
} from '@mui/material';
import AutoAwesomeOutlinedIcon from '@mui/icons-material/AutoAwesomeOutlined';
import SchoolOutlinedIcon from '@mui/icons-material/SchoolOutlined';
import BusinessOutlinedIcon from '@mui/icons-material/BusinessOutlined';
import AccountBalanceOutlinedIcon from '@mui/icons-material/AccountBalanceOutlined';
import WorkspacePremiumOutlinedIcon from '@mui/icons-material/WorkspacePremiumOutlined';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';

import BRAC_IED from '../theme/brand';

function BreakdownBlock({ title, icon, items, emptyText, accentColor, onItemClick }) {
  return (
    <Paper
      variant="outlined"
      sx={{
        p: 2,
        height: '100%',
        borderRadius: 2.5,
        borderColor: '#E8E8E8',
        backgroundColor: '#FFFFFF',
      }}
    >
      <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 1.5 }}>
        <Box sx={{ color: accentColor, display: 'flex', alignItems: 'center' }}>{icon}</Box>
        <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
          {title}
        </Typography>
      </Stack>

      {!items || items.length === 0 ? (
        <Typography variant="caption" color="text.secondary">
          {emptyText}
        </Typography>
      ) : (
        <Stack spacing={1.1}>
          {items.slice(0, 8).map((item) => (
            <Box
              key={item.label}
              onClick={() => onItemClick && onItemClick(item.label, title)}
              sx={{
                cursor: onItemClick ? 'pointer' : 'default',
                borderRadius: 1,
                px: 0.5,
                py: 0.25,
                transition: 'background-color 0.15s',
                '&:hover': onItemClick ? { backgroundColor: '#F3F3F3' } : undefined,
              }}
            >
              <Stack direction="row" justifyContent="space-between" alignItems="flex-start" sx={{ mb: 0.3 }}>
                <Typography
                  variant="caption"
                  sx={{ fontWeight: 500, color: 'text.primary', pr: 1, lineHeight: 1.35 }}
                >
                  {item.label}
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ flexShrink: 0 }}>
                  {item.count} ({item.percentage}%)
                </Typography>
              </Stack>
              <LinearProgress
                variant="determinate"
                value={Math.min(100, Math.max(4, Number(item.percentage || 0)))}
                sx={{
                  height: 6,
                  borderRadius: 3,
                  backgroundColor: '#E8E8E8',
                  '& .MuiLinearProgress-bar': { backgroundColor: accentColor, borderRadius: 3 },
                }}
              />
            </Box>
          ))}
        </Stack>
      )}
    </Paper>
  );
}

export default function CohortSummaryCard({
  summary,
  loading,
  enriching,
  expanded,
  onToggleExpand,
  onEnrichWithAI,
  onQueryPrompt,
  canEnrich,
}) {
  if (loading) {
    return (
      <Paper sx={{ p: 2.5, borderRadius: 3, border: '1px solid #E8E8E8' }}>
        <Stack direction="row" spacing={1.5} alignItems="center">
          <CircularProgress size={18} />
          <Typography variant="body2" color="text.secondary">
            Computing aggregated CV cohort summary...
          </Typography>
        </Stack>
      </Paper>
    );
  }

  if (!summary) return null;

  const needsAIEnrichment =
    summary.ai_configured &&
    summary.unique_candidates > 0 &&
    summary.ai_enriched_count < summary.unique_candidates;

  return (
    <Paper
      elevation={0}
      sx={{
        borderRadius: 3,
        border: '1px solid #E8E8E8',
        backgroundColor: '#FFFFFF',
        overflow: 'hidden',
      }}
    >
      {/* Compact Header Strip */}
      <Box
        sx={{
          px: 2.5,
          py: 1.5,
          backgroundColor: '#F8F8F8',
          borderBottom: expanded ? '1px solid #E8E8E8' : 'none',
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 1.5,
        }}
      >
        <Stack direction="row" spacing={1.5} alignItems="center" flexWrap="wrap">
          <Typography variant="subtitle1" sx={{ fontWeight: 700, color: 'text.primary' }}>
            Workspace CV Cohort Overview
          </Typography>
          <Chip size="small" label={`${summary.total_cvs} Total CVs`} variant="outlined" />
          <Chip
            size="small"
            color="primary"
            variant="outlined"
            label={`${summary.unique_candidates} Candidates`}
          />
          {summary.vector_chunks_analyzed > 0 && (
            <Chip
              size="small"
              variant="outlined"
              label={`${summary.vector_chunks_analyzed} Vector Chunks`}
            />
          )}
          <Chip
            size="small"
            color="secondary"
            variant="outlined"
            label={
              summary.avg_experience_years != null
                ? `Avg ${summary.avg_experience_years} yrs Exp`
                : 'Exp: Mixed'
            }
          />
          {summary.unique_organizations_count > 0 && (
            <Chip
              size="small"
              variant="outlined"
              label={`${summary.unique_organizations_count} Organizations`}
            />
          )}
          {summary.unique_alma_maters_count > 0 && (
            <Chip
              size="small"
              variant="outlined"
              label={`${summary.unique_alma_maters_count} Alma Maters`}
            />
          )}
        </Stack>

        <Stack direction="row" spacing={1} alignItems="center">
          {canEnrich && needsAIEnrichment && (
            <Button
              size="small"
              variant="outlined"
              disabled={enriching}
              startIcon={
                enriching ? (
                  <CircularProgress size={14} color="inherit" />
                ) : (
                  <AutoAwesomeOutlinedIcon fontSize="small" />
                )
              }
              onClick={onEnrichWithAI}
            >
              {enriching ? 'Extracting...' : 'Refine Mix with Gemini'}
            </Button>
          )}
          {summary.unique_candidates > 0 &&
            summary.ai_enriched_count >= summary.unique_candidates && (
              <Chip
                size="small"
                color="success"
                variant="outlined"
                icon={<AutoAwesomeOutlinedIcon sx={{ fontSize: 14 }} />}
                label="AI Enriched"
              />
            )}
          <Button
            size="small"
            variant="text"
            endIcon={expanded ? <ExpandLessIcon /> : <ExpandMoreIcon />}
            onClick={onToggleExpand}
          >
            {expanded ? 'Hide Analytics' : 'Show Analytics'}
          </Button>
        </Stack>
      </Box>

      <Collapse in={expanded}>
        <Box sx={{ p: 2.5 }}>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            {summary.summary_narrative} Click any institution, organization, or degree below to query matching candidates.
          </Typography>

          <Grid container spacing={2}>
            <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
              <BreakdownBlock
                title="Mix of Degrees (Full)"
                icon={<WorkspacePremiumOutlinedIcon fontSize="small" />}
                items={summary.degree_mix}
                emptyText="No degrees detected yet."
                accentColor={BRAC_IED.colors.orange}
                onItemClick={(label) =>
                  onQueryPrompt?.(`Find the best candidates holding a ${label} degree.`)
                }
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
              <BreakdownBlock
                title="Educational Qualifications"
                icon={<SchoolOutlinedIcon fontSize="small" />}
                items={summary.qualification_mix}
                emptyText="No fields of study parsed yet."
                accentColor={BRAC_IED.colors.purple}
                onItemClick={(label) =>
                  onQueryPrompt?.(`Show me strong candidates with an educational background in ${label}.`)
                }
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
              <BreakdownBlock
                title="Organizations"
                icon={<BusinessOutlinedIcon fontSize="small" />}
                items={summary.organization_mix}
                emptyText="Click 'Refine Mix with Gemini' to extract employer history."
                accentColor={BRAC_IED.colors.blue}
                onItemClick={(label) =>
                  onQueryPrompt?.(`Show me candidates who have worked at ${label}.`)
                }
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
              <BreakdownBlock
                title="Alma Maters"
                icon={<AccountBalanceOutlinedIcon fontSize="small" />}
                items={summary.alma_mater_mix}
                emptyText="Click 'Refine Mix with Gemini' to extract universities."
                accentColor={BRAC_IED.colors.green}
                onItemClick={(label) =>
                  onQueryPrompt?.(`Find candidates who studied at ${label}.`)
                }
              />
            </Grid>
          </Grid>
        </Box>
      </Collapse>
    </Paper>
  );
}
