import { useEffect, useState } from 'react';
import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  TextField,
} from '@mui/material';

const INITIAL_FORM = {
  workspace_name: '',
  job_title: '',
  department: '',
  job_description: '',
  description: '',
  status: 'active',
};

export default function WorkspaceFormDialog({
  open,
  onClose,
  onSubmit,
  initialData = null,
}) {
  const [form, setForm] = useState(INITIAL_FORM);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (initialData) {
      setForm({
        workspace_name: initialData.workspace_name || '',
        job_title: initialData.job_title || '',
        department: initialData.department || '',
        job_description: initialData.job_description || '',
        description: initialData.description || '',
        status: initialData.status || 'active',
      });
    } else {
      setForm(INITIAL_FORM);
    }
    setError('');
  }, [initialData, open]);

  const handleSave = async (event) => {
    event.preventDefault();
    if (!form.workspace_name.trim() || !form.job_title.trim() || !form.department.trim()) {
      setError('Workspace Name, Job Title, and Department are required.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      await onSubmit(form);
      onClose();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to save recruitment workspace.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <form onSubmit={handleSave}>
        <DialogTitle>
          {initialData ? 'Edit Recruitment Workspace' : 'Create Recruitment Workspace'}
        </DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            {error && <Alert severity="error">{error}</Alert>}
            <TextField
              required
              label="Workspace Name"
              placeholder="e.g., Recruitment of Programme Manager"
              value={form.workspace_name}
              onChange={(e) => setForm({ ...form, workspace_name: e.target.value })}
              fullWidth
            />
            <TextField
              required
              label="Job Title / Role"
              placeholder="e.g., Programme Manager"
              value={form.job_title}
              onChange={(e) => setForm({ ...form, job_title: e.target.value })}
              fullWidth
            />
            <TextField
              required
              label="Department"
              placeholder="e.g., Education"
              value={form.department}
              onChange={(e) => setForm({ ...form, department: e.target.value })}
              fullWidth
            />
            <FormControl fullWidth>
              <InputLabel>Workspace Status</InputLabel>
              <Select
                label="Workspace Status"
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
              >
                <MenuItem value="draft">Draft</MenuItem>
                <MenuItem value="active">Active</MenuItem>
                <MenuItem value="on_hold">On Hold</MenuItem>
                <MenuItem value="closed">Closed</MenuItem>
                <MenuItem value="archived">Archived</MenuItem>
              </Select>
            </FormControl>
            <TextField
              label="Job Description (Optional)"
              multiline
              minRows={3}
              value={form.job_description}
              onChange={(e) => setForm({ ...form, job_description: e.target.value })}
              fullWidth
            />
            <TextField
              label="Notes / Description (Optional)"
              multiline
              minRows={2}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              fullWidth
            />
          </Stack>
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2.5 }}>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" variant="contained" disabled={saving}>
            {saving ? 'Saving...' : initialData ? 'Save Changes' : 'Create Workspace'}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
