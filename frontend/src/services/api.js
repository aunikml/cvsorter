import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: 30000,
});

apiClient.interceptors.request.use((config) => {
  const token = window.localStorage.getItem('cv_intel_token');
  if (token) {
    config.headers.Authorization = `Token ${token}`;
  }
  return config;
});

let onUnauthorizedCallback = null;
export function registerUnauthorizedHandler(cb) {
  onUnauthorizedCallback = cb;
}

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401 && !error?.config?.url?.includes('/auth/login/')) {
      window.localStorage.removeItem('cv_intel_token');
      if (onUnauthorizedCallback) {
        onUnauthorizedCallback();
      }
    }
    return Promise.reject(error);
  }
);

export const dashboardService = {
  getStatistics: async () => {
    const { data } = await apiClient.get('/dashboard/statistics/');
    return data;
  },
};

export const workspaceService = {
  listWorkspaces: async (params = {}) => {
    const { data } = await apiClient.get('/workspaces/', { params });
    return data;
  },
  createWorkspace: async (payload) => {
    const { data } = await apiClient.post('/workspaces/', payload);
    return data;
  },
  getWorkspace: async (id) => {
    const { data } = await apiClient.get(`/workspaces/${id}/`);
    return data;
  },
  updateWorkspace: async (id, payload) => {
    const { data } = await apiClient.patch(`/workspaces/${id}/`, payload);
    return data;
  },
  expandJobDescription: async (id) => {
    const { data } = await apiClient.post(`/workspaces/${id}/expand-job-description/`, {}, {
      timeout: 120000,
    });
    return data;
  },
  deleteWorkspace: async (id) => {
    const { data } = await apiClient.delete(`/workspaces/${id}/`);
    return data;
  },
  getProcessingActivity: async (workspaceId) => {
    const { data } = await apiClient.get(`/workspaces/${workspaceId}/processing-activity/`);
    return data;
  },
};

export const documentService = {
  uploadBulk: async (files, onUploadProgress, workspaceId = null) => {
    const formData = new FormData();
    files.forEach((file) => {
      formData.append('files', file);
    });
    if (workspaceId) {
      formData.append('workspace_id', workspaceId);
    }
    const { data } = await apiClient.post('/documents/upload/', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
      onUploadProgress,
    });
    return data;
  },
  uploadSingleInWorkspace: async (workspaceId, file, onUploadProgress) => {
    const formData = new FormData();
    formData.append('file', file);
    const { data } = await apiClient.post(`/workspaces/${workspaceId}/upload/single/`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
      onUploadProgress,
    });
    return data;
  },
  uploadBulkInWorkspace: async (workspaceId, files, onUploadProgress) => {
    const formData = new FormData();
    files.forEach((file) => {
      formData.append('files', file);
    });
    const { data } = await apiClient.post(`/workspaces/${workspaceId}/upload/bulk/`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000,
      onUploadProgress,
    });
    return data;
  },
  importDriveFile: async (workspaceId, driveUrl) => {
    const { data } = await apiClient.post(
      `/workspaces/${workspaceId}/import/google-drive/file/`,
      { drive_url: driveUrl },
      { timeout: 120000 }
    );
    return data;
  },
  importDriveFolder: async (workspaceId, folderUrl, includeNested = false) => {
    const { data } = await apiClient.post(
      `/workspaces/${workspaceId}/import/google-drive/folder/`,
      { folder_url: folderUrl, include_nested: includeNested },
      { timeout: 180000 }
    );
    return data;
  },
  previewCsvImport: async (workspaceId, file, urlColumn = '') => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('confirm', 'false');
    if (urlColumn) {
      formData.append('url_column', urlColumn);
    }
    const { data } = await apiClient.post(`/workspaces/${workspaceId}/import/csv/`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },
  confirmCsvImport: async (workspaceId, file, urlColumn = '') => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('confirm', 'true');
    if (urlColumn) {
      formData.append('url_column', urlColumn);
    }
    const { data } = await apiClient.post(`/workspaces/${workspaceId}/import/csv/`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000,
    });
    return data;
  },
  listWorkspaceDocuments: async (workspaceId, params = {}) => {
    const { data } = await apiClient.get(`/workspaces/${workspaceId}/documents/`, { params });
    return data;
  },
  bulkAction: async (workspaceId, action, documentIds = []) => {
    if (action === 'export_csv') {
      const response = await apiClient.post(
        `/workspaces/${workspaceId}/documents/bulk-action/`,
        { action, document_ids: documentIds },
        { responseType: 'blob' }
      );
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `workspace_${workspaceId}_candidates.csv`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      return { exported: true };
    }
    const { data } = await apiClient.post(
      `/workspaces/${workspaceId}/documents/bulk-action/`,
      { action, document_ids: documentIds }
    );
    return data;
  },
  listDocuments: async (params = {}) => {
    const { data } = await apiClient.get('/documents/', { params });
    return data;
  },
  getDocument: async (id) => {
    const { data } = await apiClient.get(`/documents/${id}/`);
    return data;
  },
  updateDocument: async (id, payload) => {
    const { data } = await apiClient.patch(`/documents/${id}/`, payload);
    return data;
  },
  replaceDocumentFile: async (id, file) => {
    const formData = new FormData();
    formData.append('file', file);
    const { data } = await apiClient.patch(`/documents/${id}/`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
    });
    return data;
  },
  deleteDocument: async (id) => {
    const { data } = await apiClient.delete(`/documents/${id}/`);
    return data;
  },
  retryDocument: async (id) => {
    const { data } = await apiClient.post(`/documents/${id}/retry/`);
    return data;
  },
  reprocessDocument: async (id) => {
    const { data } = await apiClient.post(`/documents/${id}/reprocess/`);
    return data;
  },
  getDocumentStatus: async (id) => {
    const { data } = await apiClient.get(`/documents/${id}/processing-status/`);
    return data;
  },
  getDocumentMarkdown: async (id) => {
    const { data } = await apiClient.get(`/documents/${id}/markdown/`);
    return data;
  },
  getImportBatch: async (batchId) => {
    const { data } = await apiClient.get(`/import-batches/${batchId}/`);
    return data;
  },
  downloadDocument: async (id, filename = 'cv_document') => {
    const response = await apiClient.get(`/documents/${id}/download/`, {
      responseType: 'blob',
    });
    const url = window.URL.createObjectURL(new Blob([response.data]));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', filename);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },
  getDownloadUrl: (id) => `${API_BASE_URL}/documents/${id}/download/`,
};

export const candidateService = {
  listCandidates: async (params = {}) => {
    const { data } = await apiClient.get('/candidates/', { params });
    return data;
  },
  getCandidate: async (id) => {
    const { data } = await apiClient.get(`/candidates/${id}/`);
    return data;
  },
  getCandidateDocuments: async (id) => {
    const { data } = await apiClient.get(`/candidates/${id}/documents/`);
    return data;
  },
  updateCandidate: async (id, payload) => {
    const { data } = await apiClient.patch(`/candidates/${id}/`, payload);
    return data;
  },
};

export const recruitmentAiService = {
  getJDAnalysis: async (workspaceId) => {
    const { data } = await apiClient.get(`/recruitment-ai/workspaces/${workspaceId}/analyze-jd/`);
    return data;
  },
  getCohortSummary: async (workspaceId) => {
    const { data } = await apiClient.get(
      `/recruitment-ai/workspaces/${workspaceId}/cohort-summary/`
    );
    return data;
  },
  enrichCohortSummary: async (workspaceId) => {
    const { data } = await apiClient.post(
      `/recruitment-ai/workspaces/${workspaceId}/cohort-summary/`,
      {},
      { timeout: 120000 }
    );
    return data;
  },
  analyzeJD: async (workspaceId, payload = {}) => {
    const { data } = await apiClient.post(
      `/recruitment-ai/workspaces/${workspaceId}/analyze-jd/`,
      payload,
      { timeout: 60000 }
    );
    return data;
  },
  listConversations: async (workspaceId) => {
    const { data } = await apiClient.get(
      `/recruitment-ai/workspaces/${workspaceId}/conversations/`
    );
    return data;
  },
  createConversation: async (workspaceId, title = 'CV Screening Session') => {
    const { data } = await apiClient.post(
      `/recruitment-ai/workspaces/${workspaceId}/conversations/`,
      { title }
    );
    return data;
  },
  getConversation: async (conversationId) => {
    const { data } = await apiClient.get(
      `/recruitment-ai/conversations/${conversationId}/`
    );
    return data;
  },
  postMessage: async (conversationId, message, resultLimit = null) => {
    const payload = { message };
    if (resultLimit !== null && resultLimit !== undefined) {
      payload.result_limit = resultLimit;
    }
    const { data } = await apiClient.post(
      `/recruitment-ai/conversations/${conversationId}/message/`,
      payload,
      { timeout: 180000 }
    );
    return data;
  },
  getConversationResults: async (conversationId) => {
    const { data } = await apiClient.get(
      `/recruitment-ai/conversations/${conversationId}/results/`
    );
    return data;
  },
  updateSearchSession: async (sessionId, payload) => {
    const { data } = await apiClient.patch(
      `/recruitment-ai/search-sessions/${sessionId}/`,
      payload,
      { timeout: 180000 }
    );
    return data;
  },
  getResultSet: async (resultSetId) => {
    const { data } = await apiClient.get(`/recruitment-ai/results/${resultSetId}/`);
    return data;
  },
  getCandidateJDFit: async (candidateId, workspaceId, resultSetId = null, force = false) => {
    const params = { workspace_id: workspaceId };
    if (resultSetId) params.result_set_id = resultSetId;
    if (force) params.force = true;
    const { data } = await apiClient.get(
      `/recruitment-ai/candidates/${candidateId}/jd-fit/`,
      { params, timeout: 90000 }
    );
    return data;
  },
  askCandidateQuestion: async (candidateId, workspaceId, question, history = []) => {
    const { data } = await apiClient.post(
      `/recruitment-ai/candidates/${candidateId}/ask/`,
      { workspace_id: workspaceId, question, history },
      { timeout: 90000 }
    );
    return data;
  },
  compareCandidates: async (candidateIds, resultSetId = null, workspaceId = null) => {
    const payload = { candidate_ids: candidateIds };
    if (resultSetId) payload.result_set_id = resultSetId;
    if (workspaceId) payload.workspace_id = workspaceId;
    const { data } = await apiClient.post(
      '/recruitment-ai/candidates/compare/',
      payload,
      { timeout: 60000 }
    );
    return data;
  },
};

export const systemService = {
  getStatus: async () => {
    const { data } = await apiClient.get('/system/status/');
    return data;
  },
  getCurrentUser: async () => {
    const { data } = await apiClient.get('/auth/me/');
    return data;
  },
  login: async (username, password) => {
    const { data } = await apiClient.post('/auth/login/', { username, password });
    if (data.token) {
      window.localStorage.setItem('cv_intel_token', data.token);
    }
    return data;
  },
  logout: async () => {
    try {
      await apiClient.post('/auth/logout/');
    } finally {
      window.localStorage.removeItem('cv_intel_token');
    }
  },
  changePassword: async (currentPassword, newPassword) => {
    const { data } = await apiClient.post('/auth/change-password/', {
      current_password: currentPassword,
      new_password: newPassword,
    });
    return data;
  },
};

export const userService = {
  listUsers: async () => {
    const { data } = await apiClient.get('/users/');
    return data;
  },
  createUser: async (payload) => {
    const { data } = await apiClient.post('/users/', payload);
    return data;
  },
  updateUser: async (id, payload) => {
    const { data } = await apiClient.patch(`/users/${id}/`, payload);
    return data;
  },
  deactivateUser: async (id) => {
    const { data } = await apiClient.delete(`/users/${id}/`);
    return data;
  },
};

export default apiClient;
