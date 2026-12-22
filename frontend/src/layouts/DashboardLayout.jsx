import { useEffect, useState } from 'react';
import { Outlet, useLocation, useMatch, useNavigate } from 'react-router-dom';
import {
  AppBar,
  Box,
  Button,
  Chip,
  Divider,
  Drawer,
  IconButton,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Stack,
  Toolbar,
  Typography,
  useMediaQuery,
  useTheme,
} from '@mui/material';
import MenuIcon from '@mui/icons-material/Menu';
import ArrowBackOutlinedIcon from '@mui/icons-material/ArrowBackOutlined';
import DashboardOutlinedIcon from '@mui/icons-material/DashboardOutlined';
import WorkOutlineIcon from '@mui/icons-material/WorkOutline';
import CloudUploadOutlinedIcon from '@mui/icons-material/CloudUploadOutlined';
import PeopleOutlineIcon from '@mui/icons-material/PeopleOutline';
import SettingsOutlinedIcon from '@mui/icons-material/SettingsOutlined';
import ManageAccountsOutlinedIcon from '@mui/icons-material/ManageAccountsOutlined';
import DescriptionOutlinedIcon from '@mui/icons-material/DescriptionOutlined';
import FolderSharedOutlinedIcon from '@mui/icons-material/FolderSharedOutlined';
import AutoAwesomeOutlinedIcon from '@mui/icons-material/AutoAwesomeOutlined';
import ArticleOutlinedIcon from '@mui/icons-material/ArticleOutlined';
import SpaceDashboardOutlinedIcon from '@mui/icons-material/SpaceDashboardOutlined';
import LogoutOutlinedIcon from '@mui/icons-material/LogoutOutlined';

import { useAuth } from '../context/AuthContext';
import { workspaceService } from '../services/api';

const DRAWER_WIDTH = 248;

const NAV_ITEMS = [
  { label: 'Dashboard', path: '/', icon: <DashboardOutlinedIcon fontSize="small" /> },
  {
    label: 'Workspaces',
    path: '/workspaces',
    icon: <WorkOutlineIcon fontSize="small" />,
  },
  {
    label: 'Quick Upload',
    path: '/upload',
    icon: <CloudUploadOutlinedIcon fontSize="small" />,
    permission: 'cv:upload',
  },
  {
    label: 'Candidate Directory',
    path: '/candidates',
    icon: <PeopleOutlineIcon fontSize="small" />,
  },
  {
    label: 'User Management',
    path: '/users',
    icon: <ManageAccountsOutlinedIcon fontSize="small" />,
    permission: 'users:manage',
  },
  {
    label: 'System Settings',
    path: '/settings',
    icon: <SettingsOutlinedIcon fontSize="small" />,
    permission: 'system:view',
  },
];

export default function DashboardLayout() {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down('md'));
  const [mobileOpen, setMobileOpen] = useState(false);
  const [activeWorkspace, setActiveWorkspace] = useState(null);
  const location = useLocation();
  const navigate = useNavigate();
  const { user, can, logout } = useAuth();

  const workspaceBaseMatch = useMatch('/workspaces/:id');
  const workspaceSectionMatch = useMatch('/workspaces/:id/:section');
  const workspaceNestedMatch = useMatch('/workspaces/:id/*');
  const workspaceSubpath = workspaceNestedMatch?.params?.['*'] || '';
  const workspaceId =
    workspaceNestedMatch?.params?.id ||
    workspaceSectionMatch?.params?.id ||
    workspaceBaseMatch?.params?.id ||
    null;
  const workspaceSection = workspaceSectionMatch?.params?.section ||
    (workspaceId ? workspaceSubpath.split('/')[0] || 'overview' : null);
  const isCandidateCvView = Boolean(workspaceId && workspaceSubpath.startsWith('bot/cv/'));
  const isWorkspaceBotView = Boolean(workspaceId && workspaceSection === 'bot');

  useEffect(() => {
    let cancelled = false;
    if (!workspaceId) {
      setActiveWorkspace(null);
      return undefined;
    }
    workspaceService
      .getWorkspace(workspaceId)
      .then((data) => {
        if (!cancelled) setActiveWorkspace(data);
      })
      .catch(() => {
        if (!cancelled) setActiveWorkspace(null);
      });
    return () => {
      cancelled = true;
    };
  }, [workspaceId, location.pathname]);

  const visibleNavItems = NAV_ITEMS.filter(
    (item) => !item.permission || can(item.permission)
  );

  const workspaceNavItems = workspaceId
    ? [
        {
          key: 'overview',
          label: 'Overview',
          path: `/workspaces/${workspaceId}/overview`,
          icon: <SpaceDashboardOutlinedIcon fontSize="small" />,
        },
        {
          key: 'job-description',
          label: 'Job Description',
          path: `/workspaces/${workspaceId}/job-description`,
          icon: <ArticleOutlinedIcon fontSize="small" />,
        },
        {
          key: 'collection',
          label:
            activeWorkspace?.total_cvs != null
              ? `CV Collection (${activeWorkspace.total_cvs})`
              : 'CV Collection',
          path: `/workspaces/${workspaceId}/collection`,
          icon: <FolderSharedOutlinedIcon fontSize="small" />,
        },
        {
          key: 'bot',
          label: 'AI Sorter Bot',
          path: `/workspaces/${workspaceId}/bot`,
          icon: <AutoAwesomeOutlinedIcon fontSize="small" />,
        },
      ]
    : [];

  const isRouteActive = (path) => {
    if (path === '/') return location.pathname === '/';
    return location.pathname.startsWith(path);
  };

  const currentWorkspaceLabel = isCandidateCvView
    ? 'Candidate CV'
    : workspaceNavItems.find((item) => item.key === workspaceSection)?.label || 'Workspace';

  const headerTitle = workspaceId
    ? `${activeWorkspace?.workspace_name || 'Workspace'} — ${currentWorkspaceLabel.replace(/\s*\(\d+\)$/, '')}`
    : visibleNavItems.find((i) => isRouteActive(i.path))?.label || 'CV Intelligence';

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  const drawerContent = (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <Box sx={{ px: 2.5, py: 2.25 }}>
        <Stack direction="row" spacing={1.25} alignItems="center">
          <Box
            sx={{
              width: 34,
              height: 34,
              borderRadius: 2,
              backgroundColor: 'primary.main',
              color: '#FFFFFF',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <DescriptionOutlinedIcon fontSize="small" />
          </Box>
          <Box>
            <Typography variant="subtitle1" sx={{ fontWeight: 700, lineHeight: 1.2 }}>
              CV Intelligence
            </Typography>
            <Typography variant="caption" color="text.secondary">
              Candidate Platform
            </Typography>
          </Box>
        </Stack>
      </Box>

      <Divider />

      {workspaceId ? (
        <Box sx={{ px: 1.5, py: 2, flexGrow: 1, display: 'flex', flexDirection: 'column' }}>
          <Button
            size="small"
            startIcon={<ArrowBackOutlinedIcon fontSize="small" />}
            onClick={() => {
              navigate('/workspaces');
              if (isMobile) setMobileOpen(false);
            }}
            sx={{ justifyContent: 'flex-start', mb: 1.5, color: 'text.secondary' }}
          >
            All Workspaces
          </Button>

          <Box
            sx={{
              px: 1.5,
              py: 1.25,
              mb: 1.5,
              borderRadius: 2,
              backgroundColor: '#F8F8F8',
              border: '1px solid #E8E8E8',
            }}
          >
            <Typography
              variant="subtitle2"
              sx={{ fontWeight: 700, color: 'text.primary', lineHeight: 1.3 }}
              noWrap
            >
              {activeWorkspace?.workspace_name || 'Recruitment Workspace'}
            </Typography>
            <Typography variant="caption" color="text.secondary" noWrap display="block">
              {activeWorkspace?.job_title || 'Loading workspace...'}
            </Typography>
          </Box>

          <List disablePadding>
            {workspaceNavItems.map((item) => {
              const active = workspaceSection === item.key;
              return (
                <ListItemButton
                  key={item.key}
                  selected={active}
                  onClick={() => {
                    navigate(item.path);
                    if (isMobile) setMobileOpen(false);
                  }}
                  sx={{
                    borderRadius: 2,
                    mb: 0.5,
                    '&.Mui-selected': {
                      backgroundColor: 'rgba(255, 81, 0, 0.10)',
                      color: 'primary.dark',
                      '& .MuiListItemIcon-root': { color: 'primary.main' },
                      '&:hover': { backgroundColor: 'rgba(255, 81, 0, 0.14)' },
                    },
                  }}
                >
                  <ListItemIcon sx={{ minWidth: 36, color: 'text.secondary' }}>
                    {item.icon}
                  </ListItemIcon>
                  <ListItemText
                    primary={item.label}
                    primaryTypographyProps={{
                      fontSize: '0.875rem',
                      fontWeight: active ? 700 : 500,
                    }}
                  />
                </ListItemButton>
              );
            })}
          </List>
        </Box>
      ) : (
        <List sx={{ px: 1.5, py: 2, flexGrow: 1 }}>
          {visibleNavItems.map((item) => {
            const active = isRouteActive(item.path);
            return (
              <ListItemButton
                key={item.path}
                selected={active}
                onClick={() => {
                  navigate(item.path);
                  if (isMobile) setMobileOpen(false);
                }}
                sx={{
                  borderRadius: 2,
                  mb: 0.5,
                  '&.Mui-selected': {
                    backgroundColor: 'rgba(255, 81, 0, 0.10)',
                    color: 'primary.dark',
                    '& .MuiListItemIcon-root': { color: 'primary.main' },
                    '&:hover': { backgroundColor: 'rgba(255, 81, 0, 0.14)' },
                  },
                }}
              >
                <ListItemIcon sx={{ minWidth: 36, color: 'text.secondary' }}>
                  {item.icon}
                </ListItemIcon>
                <ListItemText
                  primary={item.label}
                  primaryTypographyProps={{
                    fontSize: '0.875rem',
                    fontWeight: active ? 700 : 500,
                  }}
                />
              </ListItemButton>
            );
          })}
        </List>
      )}

      <Divider />
      <Box sx={{ p: 2 }}>
        <Typography variant="caption" color="text.primary" sx={{ fontWeight: 500 }} display="block">
          {user?.username || 'Signed In'}
        </Typography>
        <Typography variant="caption" color="text.secondary" sx={{ textTransform: 'capitalize' }}>
          Role: {user?.role || 'reviewer'}
        </Typography>
      </Box>
    </Box>
  );

  return (
    <Box sx={{ display: 'flex', minHeight: '100vh', backgroundColor: 'background.default' }}>
      <AppBar
        position="fixed"
        color="inherit"
        elevation={0}
        sx={{
          width: { md: `calc(100% - ${DRAWER_WIDTH}px)` },
          ml: { md: `${DRAWER_WIDTH}px` },
          borderBottom: '1px solid #E8E8E8',
          borderTop: 0,
          borderLeft: 0,
          borderRight: 0,
          borderRadius: 0,
          backgroundColor: '#FFFFFF',
        }}
      >
        <Toolbar sx={{ justifyContent: 'space-between', minHeight: 64 }}>
          <Stack direction="row" alignItems="center" spacing={1.5} sx={{ minWidth: 0 }}>
            {isMobile && (
              <IconButton
                edge="start"
                onClick={() => setMobileOpen(!mobileOpen)}
                aria-label="Toggle navigation menu"
              >
                <MenuIcon />
              </IconButton>
            )}
            <Typography variant="h6" color="text.primary" noWrap>
              {headerTitle}
            </Typography>
          </Stack>

          <Stack direction="row" spacing={1} alignItems="center" sx={{ flexShrink: 0 }}>
            {user && (
              <Chip
                size="small"
                label={`${user.username} (${user.role})`}
                variant="outlined"
                sx={{
                  textTransform: 'capitalize',
                  display: { xs: 'none', lg: 'inline-flex' },
                }}
              />
            )}
            <Button
              variant="contained"
              size="small"
              startIcon={<WorkOutlineIcon />}
              onClick={() => navigate('/workspaces')}
              sx={{ whiteSpace: 'nowrap' }}
            >
              Workspaces
            </Button>
            <Button
              variant="outlined"
              size="small"
              startIcon={<LogoutOutlinedIcon />}
              onClick={handleLogout}
              sx={{ whiteSpace: 'nowrap' }}
            >
              Sign Out
            </Button>
          </Stack>
        </Toolbar>
      </AppBar>

      <Box component="nav" sx={{ width: { md: DRAWER_WIDTH }, flexShrink: { md: 0 } }}>
        <Drawer
          variant={isMobile ? 'temporary' : 'permanent'}
          open={isMobile ? mobileOpen : true}
          onClose={() => setMobileOpen(false)}
          ModalProps={{ keepMounted: true }}
          sx={{
            '& .MuiDrawer-paper': {
              width: DRAWER_WIDTH,
              boxSizing: 'border-box',
              borderRight: '1px solid #E8E8E8',
              borderRadius: 0,
              boxShadow: 'none',
            },
          }}
        >
          {drawerContent}
        </Drawer>
      </Box>

      <Box
        component="main"
        sx={
          isWorkspaceBotView
            ? {
                flexGrow: 1,
                mt: '64px',
                height: 'calc(100vh - 64px)',
                width: { md: `calc(100% - ${DRAWER_WIDTH}px)` },
                overflow: 'hidden',
                p: 0,
              }
            : {
                flexGrow: 1,
                p: { xs: 2, sm: 3 },
                mt: '64px',
                width: { md: `calc(100% - ${DRAWER_WIDTH}px)` },
                maxWidth: 1400,
              }
        }
      >
        <Outlet />
      </Box>
    </Box>
  );
}
