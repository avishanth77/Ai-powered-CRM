import api from './axios';

export const partnerApi = {
  // Partner Organisations
  getPartners: async (params = {}) => {
    const res = await api.get('/api/partners/', { params });
    return res.data;
  },

  getPartnerById: async (id) => {
    const res = await api.get(`/api/partners/${id}/`);
    return res.data;
  },

  createPartner: async (data) => {
    const res = await api.post('/api/partners/', data);
    return res.data;
  },

  updatePartner: async (id, data) => {
    const res = await api.patch(`/api/partners/${id}/`, data);
    return res.data;
  },

  deletePartner: async (id) => {
    const res = await api.delete(`/api/partners/${id}/`);
    return res.data;
  },

  transitionPartnerStatus: async (id, data) => {
    const res = await api.post(`/api/partners/${id}/transition-status/`, data);
    return res.data;
  },

  // Internal Partner Hub Dashboard & External Partner Portal Summary
  getDashboard: async (params = {}) => {
    const res = await api.get('/api/partners/dashboard/', { params });
    return res.data;
  },

  getPortalSummary: async (params = {}) => {
    const res = await api.get('/api/partners/portal-summary/', { params });
    return res.data;
  },

  // Partner Users
  getPartnerUsers: async (params = {}) => {
    const res = await api.get('/api/partners/users/', { params });
    return res.data;
  },

  createPartnerUser: async (data) => {
    const res = await api.post('/api/partners/users/', data);
    return res.data;
  },

  updatePartnerUser: async (id, data) => {
    const res = await api.patch(`/api/partners/users/${id}/`, data);
    return res.data;
  },

  deletePartnerUser: async (id) => {
    const res = await api.delete(`/api/partners/users/${id}/`);
    return res.data;
  },

  // Partner Product Authorisations
  getPartnerProducts: async (params = {}) => {
    const res = await api.get('/api/partners/products/', { params });
    return res.data;
  },

  createPartnerProduct: async (data) => {
    const res = await api.post('/api/partners/products/', data);
    return res.data;
  },

  updatePartnerProduct: async (id, data) => {
    const res = await api.patch(`/api/partners/products/${id}/`, data);
    return res.data;
  },

  deletePartnerProduct: async (id) => {
    const res = await api.delete(`/api/partners/products/${id}/`);
    return res.data;
  },

  // Deal Registrations
  getDealRegistrations: async (params = {}) => {
    const res = await api.get('/api/partners/deal-registrations/', { params });
    return res.data;
  },

  getDealRegistrationById: async (id) => {
    const res = await api.get(`/api/partners/deal-registrations/${id}/`);
    return res.data;
  },

  createDealRegistration: async (data) => {
    const res = await api.post('/api/partners/deal-registrations/', data);
    return res.data;
  },

  updateDealRegistration: async (id, data) => {
    const res = await api.patch(`/api/partners/deal-registrations/${id}/`, data);
    return res.data;
  },

  reviewDealRegistration: async (id, data) => {
    const res = await api.post(`/api/partners/deal-registrations/${id}/review/`, data);
    return res.data;
  },

  // Commissions & Payouts
  getCommissions: async (params = {}) => {
    const res = await api.get('/api/partners/commissions/', { params });
    return res.data;
  },

  createCommission: async (data) => {
    const res = await api.post('/api/partners/commissions/', data);
    return res.data;
  },

  approveCommission: async (id, data = {}) => {
    const res = await api.post(`/api/partners/commissions/${id}/approve/`, data);
    return res.data;
  },

  markCommissionPaid: async (id, data = {}) => {
    const res = await api.post(`/api/partners/commissions/${id}/mark-paid/`, data);
    return res.data;
  },

  // Certifications
  getCertifications: async (params = {}) => {
    const res = await api.get('/api/partners/certifications/', { params });
    return res.data;
  },

  createCertification: async (data) => {
    const res = await api.post('/api/partners/certifications/', data);
    return res.data;
  },

  updateCertification: async (id, data) => {
    const res = await api.patch(`/api/partners/certifications/${id}/`, data);
    return res.data;
  },

  deleteCertification: async (id) => {
    const res = await api.delete(`/api/partners/certifications/${id}/`);
    return res.data;
  },
};

export default partnerApi;
