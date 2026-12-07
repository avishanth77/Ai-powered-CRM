import api from './axios';

export const contactApi = {
  getContacts: async (params = {}) => {
    const response = await api.get('/api/contacts/', { params });
    return response.data;
  },

  getContactById: async (id) => {
    const response = await api.get(`/api/contacts/${id}/`);
    return response.data;
  },

  createContact: async (data) => {
    const response = await api.post('/api/contacts/', data);
    return response.data;
  },

  updateContact: async (id, data) => {
    const response = await api.patch(`/api/contacts/${id}/`, data);
    return response.data;
  },

  deleteContact: async (id) => {
    const response = await api.delete(`/api/contacts/${id}/`);
    return response.data;
  },

  convertToLead: async (id, data = {}) => {
    const response = await api.post(`/api/contacts/${id}/convert-to-lead/`, data);
    return response.data;
  },
};
