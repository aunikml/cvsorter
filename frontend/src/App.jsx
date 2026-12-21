import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { CssBaseline, ThemeProvider } from '@mui/material';

import theme from './theme/theme';
import { AuthProvider } from './context/AuthContext';
import ProtectedRoute from './components/ProtectedRoute';
import DashboardLayout from './layouts/DashboardLayout';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import WorkspacesPage from './pages/WorkspacesPage';
import WorkspaceDetailPage from './pages/WorkspaceDetailPage';
import DocumentDetailPage from './pages/DocumentDetailPage';
import UploadPage from './pages/UploadPage';
import CandidateDirectoryPage from './pages/CandidateDirectoryPage';
import CandidateProfilePage from './pages/CandidateProfilePage';
import CandidateCvPage from './pages/CandidateCvPage';
import SystemSettingsPage from './pages/SystemSettingsPage';
import UsersPage from './pages/UsersPage';

export default function App() {
  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              element={
                <ProtectedRoute>
                  <DashboardLayout />
                </ProtectedRoute>
              }
            >
              <Route path="/" element={<DashboardPage />} />
              <Route path="/workspaces" element={<WorkspacesPage />} />
              <Route path="/workspaces/:id" element={<WorkspaceDetailPage />} />
              <Route path="/workspaces/:id/:section" element={<WorkspaceDetailPage />} />
              <Route
                path="/workspaces/:id/bot/cv/:candidateId"
                element={<CandidateCvPage />}
              />
              <Route path="/documents/:id" element={<DocumentDetailPage />} />
              <Route
                path="/upload"
                element={
                  <ProtectedRoute permission="cv:upload">
                    <UploadPage />
                  </ProtectedRoute>
                }
              />
              <Route path="/candidates" element={<CandidateDirectoryPage />} />
              <Route path="/candidates/:id" element={<CandidateProfilePage />} />
              <Route
                path="/settings"
                element={
                  <ProtectedRoute permission="system:view">
                    <SystemSettingsPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/users"
                element={
                  <ProtectedRoute permission="users:manage">
                    <UsersPage />
                  </ProtectedRoute>
                }
              />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}
