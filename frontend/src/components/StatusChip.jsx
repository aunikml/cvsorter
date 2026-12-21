import { Chip } from '@mui/material';

const STATUS_MAP = {
  uploaded: { label: 'Uploaded', color: 'default' },
  pending: { label: 'Pending', color: 'warning' },
  queued: { label: 'Queued', color: 'info' },
  extracting: { label: 'Extracting', color: 'info' },
  markdown_generated: { label: 'Markdown Generated', color: 'info' },
  vectorizing: { label: 'Vectorizing', color: 'info' },
  processing: { label: 'Processing', color: 'info' },
  completed: { label: 'Completed', color: 'success' },
  completed_with_errors: { label: 'Completed w/ Errors', color: 'warning' },
  in_progress: { label: 'In Progress', color: 'info' },
  skipped: { label: 'Deferred', color: 'warning' },
  failed: { label: 'Failed', color: 'error' },
  duplicate: { label: 'Duplicate', color: 'warning' },
  rejected: { label: 'Rejected', color: 'error' },
  draft: { label: 'Draft', color: 'default' },
  active: { label: 'Active', color: 'success' },
  on_hold: { label: 'On Hold', color: 'warning' },
  closed: { label: 'Closed', color: 'default' },
  archived: { label: 'Archived', color: 'default' },
  shortlisted: { label: 'Shortlisted', color: 'success' },
};

export default function StatusChip({ status, size = 'small' }) {
  const key = (status || '').toLowerCase();
  const cfg = STATUS_MAP[key] || { label: status || 'Unknown', color: 'default' };
  return (
    <Chip
      label={cfg.label}
      color={cfg.color}
      size={size}
      variant="outlined"
      sx={{ fontWeight: 600 }}
    />
  );
}
