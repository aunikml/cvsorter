import { useCallback, useEffect, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  IconButton,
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
  Tooltip,
  Typography,
} from '@mui/material';
import PersonAddOutlinedIcon from '@mui/icons-material/PersonAddOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import BlockOutlinedIcon from '@mui/icons-material/BlockOutlined';

import PageTransition from '../components/PageTransition';
import { useAuth } from '../context/AuthContext';
import { userService } from '../services/api';

const ROLE_LABELS = {
  admin: { label: 'Admin', color: 'primary' },
  recruiter: { label: 'Recruiter', color: 'secondary' },
  reviewer: { label: 'Reviewer', color: 'default' },
};

const EMPTY_CREATE = {
  username: '',
  email: '',
  first_name: '',
  last_name: '',
  password: '',
  role: 'recruiter',
  department: '',
};

export default function UsersPage() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingUser, setEditingUser] = useState(null);
  const [form, setForm] = useState(EMPTY_CREATE);
  const [saving, setSaving] = useState(false);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await userService.listUsers();
      setUsers(Array.isArray(data) ? data : data.results || []);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to load user accounts.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  const openCreate = () => {
    setEditingUser(null);
    setForm(EMPTY_CREATE);
    setDialogOpen(true);
  };

  const openEdit = (u) => {
    setEditingUser(u);
    setForm({
      username: u.username,
      email: u.email || '',
      first_name: u.first_name || '',
      last_name: u.last_name || '',
      password: '',
      role: u.role || 'reviewer',
      department: u.department || '',
    });
    setDialogOpen(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      if (editingUser) {
        const payload = {
          email: form.email,
          first_name: form.first_name,
          last_name: form.last_name,
          role: form.role,
          department: form.department,
        };
        if (form.password) payload.password = form.password;
        await userService.updateUser(editingUser.id, payload);
      } else {
        await userService.createUser(form);
      }
      setDialogOpen(false);
      await loadUsers();
    } catch (err) {
      const detail = err?.response?.data?.detail || JSON.stringify(err?.response?.data || {});
      setError(detail || 'Failed to save user.');
    } finally {
      setSaving(false);
    }
  };

  const handleToggleActive = async (u) => {
    try {
      await userService.updateUser(u.id, { is_active: !u.is_active });
      await loadUsers();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Unable to update user status.');
    }
  };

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
            <Typography variant="h4">User & Role Management</Typography>
            <Typography variant="body2" sx={{ mt: 0.5 }}>
              Create user accounts and assign Admin, Recruiter, or Hiring Manager (Reviewer) access.
            </Typography>
          </Box>
          <Button
            variant="contained"
            startIcon={<PersonAddOutlinedIcon />}
            onClick={openCreate}
          >
            Add User
          </Button>
        </Stack>

        {error && <Alert severity="error">{error}</Alert>}

        {loading ? (
          <Skeleton variant="rounded" height={240} />
        ) : (
          <TableContainer component={Paper}>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Username</TableCell>
                  <TableCell>Name</TableCell>
                  <TableCell>Email</TableCell>
                  <TableCell>Role</TableCell>
                  <TableCell>Department</TableCell>
                  <TableCell>Status</TableCell>
                  <TableCell align="right">Actions</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {users.map((u) => {
                  const roleCfg = ROLE_LABELS[u.role] || { label: u.role, color: 'default' };
                  const isSelf = currentUser?.id === u.id;
                  return (
                    <TableRow key={u.id} hover>
                      <TableCell sx={{ fontWeight: 500 }}>
                        {u.username} {isSelf ? '(You)' : ''}
                      </TableCell>
                      <TableCell>
                        {[u.first_name, u.last_name].filter(Boolean).join(' ') || '—'}
                      </TableCell>
                      <TableCell>{u.email || '—'}</TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          label={roleCfg.label}
                          color={roleCfg.color}
                          variant="outlined"
                        />
                      </TableCell>
                      <TableCell>{u.department || '—'}</TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          label={u.is_active ? 'Active' : 'Inactive'}
                          color={u.is_active ? 'success' : 'default'}
                          variant="outlined"
                        />
                      </TableCell>
                      <TableCell align="right">
                        <Tooltip title="Edit User & Role">
                          <IconButton size="small" onClick={() => openEdit(u)}>
                            <EditOutlinedIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                        {!isSelf && (
                          <Tooltip title={u.is_active ? 'Deactivate User' : 'Reactivate User'}>
                            <IconButton
                              size="small"
                              color={u.is_active ? 'error' : 'success'}
                              onClick={() => handleToggleActive(u)}
                            >
                              <BlockOutlinedIcon fontSize="small" />
                            </IconButton>
                          </Tooltip>
                        )}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </TableContainer>
        )}

        <Dialog open={dialogOpen} onClose={() => setDialogOpen(false)} fullWidth maxWidth="sm">
          <form onSubmit={handleSubmit}>
            <DialogTitle>{editingUser ? `Edit ${editingUser.username}` : 'Create User'}</DialogTitle>
            <DialogContent>
              <Stack spacing={2} sx={{ mt: 1 }}>
                {!editingUser && (
                  <TextField
                    required
                    label="Username"
                    value={form.username}
                    onChange={(e) => setForm({ ...form, username: e.target.value })}
                    fullWidth
                  />
                )}
                <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
                  <TextField
                    label="First Name"
                    value={form.first_name}
                    onChange={(e) => setForm({ ...form, first_name: e.target.value })}
                    fullWidth
                  />
                  <TextField
                    label="Last Name"
                    value={form.last_name}
                    onChange={(e) => setForm({ ...form, last_name: e.target.value })}
                    fullWidth
                  />
                </Stack>
                <TextField
                  label="Email"
                  type="email"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  fullWidth
                />
                <FormControl fullWidth>
                  <InputLabel>Role</InputLabel>
                  <Select
                    label="Role"
                    value={form.role}
                    onChange={(e) => setForm({ ...form, role: e.target.value })}
                  >
                    <MenuItem value="admin">Admin (Full Access)</MenuItem>
                    <MenuItem value="recruiter">Recruiter (Workspaces & CV Management)</MenuItem>
                    <MenuItem value="reviewer">Reviewer / Hiring Manager (Read-Only)</MenuItem>
                  </Select>
                </FormControl>
                <TextField
                  label="Department"
                  value={form.department}
                  onChange={(e) => setForm({ ...form, department: e.target.value })}
                  fullWidth
                />
                <TextField
                  required={!editingUser}
                  label={editingUser ? 'New Password (optional)' : 'Password (min 8 chars)'}
                  type="password"
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                  fullWidth
                />
              </Stack>
            </DialogContent>
            <DialogActions sx={{ px: 3, pb: 2.5 }}>
              <Button onClick={() => setDialogOpen(false)} disabled={saving}>
                Cancel
              </Button>
              <Button type="submit" variant="contained" disabled={saving}>
                {saving ? 'Saving...' : editingUser ? 'Save Changes' : 'Create User'}
              </Button>
            </DialogActions>
          </form>
        </Dialog>
      </Stack>
    </PageTransition>
  );
}
