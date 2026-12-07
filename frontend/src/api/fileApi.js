import api from './axios';

export const fileApi = {
  getFiles: async (params = {}) => {
    const response = await api.get('/api/files/', { params });
    return response.data;
  },

  uploadFile: async (formData) => {
    const response = await api.post('/api/files/', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },

  updateFile: async (id, data) => {
    const response = await api.patch(`/api/files/${id}/`, data);
    return response.data;
  },

  deleteFile: async (id) => {
    const response = await api.delete(`/api/files/${id}/`);
    return response.data;
  },

  downloadFile: async (id, filename) => {
    const response = await api.get(`/api/files/${id}/download/`, {
      responseType: 'blob',
    });
    const url = window.URL.createObjectURL(new Blob([response.data]));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', filename || `file-${id}`);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },

  previewFile: async (id) => {
    const response = await api.get(`/api/files/${id}/preview/`, {
      responseType: 'blob',
    });
    return {
      blob: response.data,
      contentType: response.headers['content-type'] || response.data.type || '',
    };
  },
};
