import { useEffect, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Paper,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import AutoAwesomeOutlinedIcon from '@mui/icons-material/AutoAwesomeOutlined';
import SaveOutlinedIcon from '@mui/icons-material/SaveOutlined';
import RefreshOutlinedIcon from '@mui/icons-material/RefreshOutlined';

import { workspaceService } from '../services/api';

function extractApiError(err, fallback) {
  const data = err?.response?.data;
  if (!data) return fallback;
  if (typeof data === 'string') return data;
  if (data.detail) return data.detail;
  const firstKey = Object.keys(data)[0];
  if (!firstKey) return fallback;
  const value = data[firstKey];
  return `${firstKey.replaceAll('_', ' ')}: ${Array.isArray(value) ? value[0] : value}`;
}

export default function WorkspaceJobDescriptionEditor({ workspace, canEdit, onUpdated }) {
  const savedExpanded = workspace?.expanded_job_description || '';
  const originalJd = workspace?.job_description || '';

  const [value, setValue] = useState(savedExpanded || originalJd);
  const [saving, setSaving] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    setValue(workspace?.expanded_job_description || workspace?.job_description || '');
    setError('');
    setNotice('');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspace?.id]);

  useEffect(() => {
    if (savedExpanded) setValue(savedExpanded);
  }, [savedExpanded]);

  const trimmedValue = value.trim();
  const savedValue = (savedExpanded || '').trim();
  const isDirty = trimmedValue !== savedValue;

  const handleSave = async () => {
    if (!trimmedValue) {
      setError('Job description cannot be empty.');
      return;
    }
    setSaving(true);
    setError('');
    setNotice('');
    try {
      await workspaceService.updateWorkspace(workspace.id, {
        expanded_job_description: trimmedValue,
      });
      setNotice('Job description saved. Future AI sorter searches will use this edited version.');
      onUpdated?.();
    } catch (err) {
      setError(extractApiError(err, 'Failed to save job description.'));
    } finally {
      setSaving(false);
    }
  };

  const handleRegenerate = async () => {
    setRegenerating(true);
    setError('');
    setNotice('');
    try {
      const updated = await workspaceService.expandJobDescription(workspace.id);
      const nextExpanded = updated?.expanded_job_description || '';
      if (nextExpanded) setValue(nextExpanded);
      setNotice('AI regenerated the job description and saved it. You can keep editing and save again.');
      onUpdated?.();
    } catch (err) {
      setError(extractApiError(err, 'Failed to regenerate job description with AI.'));
    } finally {
      setRegenerating(false);
    }
  };

  const busy = saving || regenerating;

  return (
    <Stack spacing={2.5}>
      <Paper sx={{ p: 3 }}>
        <Stack spacing={2.5}>
          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            justifyContent="space-between"
            alignItems={{ xs: 'flex-start', sm: 'center' }}
            spacing={1.5}
          >
            <Stack direction="row" spacing={1} alignItems="center">
              <AutoAwesomeOutlinedIcon color="primary" />
              <Box>
                <Typography variant="h6">Job Description</Typography>
                <Typography variant="caption" color="text.secondary">
                  AI-expanded and editable — this is the version the AI Sorter Bot uses.
                </Typography>
              </Box>
            </Stack>
            <Chip
              size="small"
              variant="outlined"
              color={savedExpanded ? 'primary' : 'default'}
              label={savedExpanded ? 'AI-Expanded' : 'Not expanded yet'}
              sx={{ fontWeight: 600 }}
            />
          </Stack>

          {error && <Alert severity="error">{error}</Alert>}
          {notice && <Alert severity="success">{notice}</Alert>}
          {!canEdit && (
            <Alert severity="info">
              You have read-only access. Only Admins and Recruiters can edit the job description.
            </Alert>
          )}

          <Box
            sx={{
              p: 2,
              borderRadius: 2,
              border: '1px solid #E2E8F0',
              backgroundColor: '#F8FAFC',
            }}
          >
            <Typography variant="caption" sx={{ fontWeight: 700, color: 'text.secondary' }}>
              Original job description (source input)
            </Typography>
            <Typography
              variant="body2"
              sx={{ whiteSpace: 'pre-wrap', mt: 0.75, maxHeight: 180, overflowY: 'auto' }}
            >
              {originalJd || 'No original job description recorded.'}
            </Typography>
          </Box>

          <TextField
            label="Expanded Job Description (Markdown supported)"
            multiline
            minRows={16}
            maxRows={34}
            value={value}
            onChange={(e) => {
              setValue(e.target.value);
              if (notice) setNotice('');
            }}
            disabled={!canEdit}
            helperText={`${value.length} characters · The sorter bot analyzes future searches against this text.`}
            fullWidth
            sx={{
              '& .MuiInputBase-root': {
                fontFamily: '"JetBrains Mono", Consolas, monospace',
                fontSize: '0.85rem',
                lineHeight: 1.6,
                alignItems: 'flex-start',
              },
            }}
          />

          {canEdit && (
            <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5} alignItems={{ sm: 'center' }}>
              <Button
                variant="contained"
                startIcon={saving ? <CircularProgress size={16} color="inherit" /> : <SaveOutlinedIcon />}
                onClick={handleSave}
                disabled={busy || !trimmedValue || !isDirty}
              >
                {saving ? 'Saving...' : 'Save Changes'}
              </Button>
              <Button
                variant="outlined"
                startIcon={
                  regenerating ? (
                    <CircularProgress size={16} />
                  ) : (
                    <RefreshOutlinedIcon />
                  )
                }
                onClick={handleRegenerate}
                disabled={busy || !originalJd}
              >
                {regenerating ? 'Expanding with AI...' : 'Regenerate with AI'}
              </Button>
              {isDirty && (
                <Typography variant="caption" color="warning.main" sx={{ fontWeight: 600 }}>
                  Unsaved changes
                </Typography>
              )}
            </Stack>
          )}

          {!isDirty && savedExpanded && canEdit && (
            <Typography variant="caption" color="text.secondary">
              All changes are saved.
            </Typography>
          )}
        </Stack>
      </Paper>
    </Stack>
  );
}
