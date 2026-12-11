import React, { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { partnerApi } from '../api/partnerApi';
import { productApi } from '../api/productApi';
import { userApi } from '../api/userApi';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { useDialogA11y } from '../hooks/useDialogA11y';
import { formatCurrency, formatDate } from '../utils/formatters';
import { extractErrorMessage } from '../utils/validation';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { EmptyState } from '../components/EmptyState';
import { SearchBar } from '../components/SearchBar';
import {
  Handshake,
  Plus,
  Building2,
  CheckCircle2,
  Clock,
  AlertTriangle,
  IndianRupee,
  TrendingUp,
  Award,
  Package,
  Users as UsersIcon,
  FileCheck2,
  ShieldCheck,
  ArrowRight,
  ExternalLink,
  Edit,
  Eye,
  X,
  Check,
  Ban,
  BadgeCheck,
  Globe,
  Mail,
  Phone,
  Trash2,
} from 'lucide-react';

const PARTNER_STATUSES = [
  'PROSPECT',
  'ONBOARDING',
  'ENABLED',
  'AUTHORISED',
  'ACTIVE',
  'SUSPENDED',
  'INACTIVE',
];

const LIFECYCLE_FLOW = ['PROSPECT', 'ONBOARDING', 'ENABLED', 'AUTHORISED', 'ACTIVE'];

const NEXT_STATUS_TRANSITIONS = {
  PROSPECT: ['ONBOARDING', 'SUSPENDED', 'INACTIVE'],
  ONBOARDING: ['ENABLED', 'SUSPENDED', 'INACTIVE'],
  ENABLED: ['AUTHORISED', 'SUSPENDED', 'INACTIVE'],
  AUTHORISED: ['ACTIVE', 'SUSPENDED', 'INACTIVE'],
  ACTIVE: ['SUSPENDED', 'INACTIVE'],
  SUSPENDED: ['ACTIVE', 'AUTHORISED', 'INACTIVE'],
  INACTIVE: ['ONBOARDING', 'ACTIVE'],
};

const PARTNER_TYPES = [
  { value: 'RESELLER', label: 'Reseller' },
  { value: 'REFERRAL', label: 'Referral' },
  { value: 'SYSTEM_INTEGRATOR', label: 'System Integrator' },
  { value: 'DISTRIBUTOR', label: 'Distributor' },
  { value: 'TECHNOLOGY', label: 'Technology Partner' },
];

const getStatusBadgeClass = (status) => {
  switch ((status || '').toUpperCase()) {
    case 'ACTIVE':
    case 'AUTHORISED':
    case 'APPROVED':
    case 'ACCEPTED':
    case 'CONVERTED':
    case 'PAID':
    case 'CERTIFIED':
      return 'badge-success';
    case 'ENABLED':
    case 'ONBOARDING':
    case 'SUBMITTED':
    case 'IN_PROGRESS':
      return 'badge-primary';
    case 'PENDING':
    case 'PROSPECT':
    case 'ESTIMATED':
    case 'CONFLICT_REVIEW':
    case 'NOT_STARTED':
      return 'partner-warning-badge';
    case 'SUSPENDED':
    case 'REJECTED':
    case 'CANCELLED':
    case 'EXPIRED':
      return 'badge-danger';
    default:
      return 'badge-neutral';
  }
};

const asArray = (res) => {
  if (Array.isArray(res)) return res;
  if (Array.isArray(res?.results)) return res.results;
  if (Array.isArray(res?.data)) return res.data;
  return [];
};

export const Partners = () => {
  const { isAdmin, isManagerOrAdmin, isPartnerManager } = useAuth();
  const { showToast } = useToast();
  const canEditPartners = isManagerOrAdmin || isPartnerManager;

  const [activeTab, setActiveTab] = useState('directory');
  const [loading, setLoading] = useState(true);

  // Core data
  const [dashboard, setDashboard] = useState(null);
  const [partners, setPartners] = useState([]);
  const [dealRegs, setDealRegs] = useState([]);
  const [partnerProducts, setPartnerProducts] = useState([]);
  const [certifications, setCertifications] = useState([]);
  const [commissions, setCommissions] = useState([]);
  const [catalogProducts, setCatalogProducts] = useState([]);
  const [allUsers, setAllUsers] = useState([]);

  // Filters
  const [search, setSearch] = useState('');
  const [partnerStatusFilter, setPartnerStatusFilter] = useState('');
  const [dealStatusFilter, setDealStatusFilter] = useState('');
  const [commissionStatusFilter, setCommissionStatusFilter] = useState('');

  // Partner Create / Edit Modal
  const [partnerModalOpen, setPartnerModalOpen] = useState(false);
  const [editingPartner, setEditingPartner] = useState(null);
  const [partnerForm, setPartnerForm] = useState({
    name: '',
    code: '',
    partner_type: 'RESELLER',
    status: 'PROSPECT',
    primary_contact_name: '',
    primary_contact_email: '',
    primary_contact_phone: '',
    territory: '',
    country: '',
    city: '',
    website: '',
    default_commission_pct: '10.00',
    commercial_terms: '',
  });
  const [savingPartner, setSavingPartner] = useState(false);

  // Partner Detail Modal
  const [detailModalOpen, setDetailModalOpen] = useState(false);
  const [selectedPartner, setSelectedPartner] = useState(null);
  const [selectedPartnerUsers, setSelectedPartnerUsers] = useState([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [transitionTarget, setTransitionTarget] = useState('');
  const [transitioning, setTransitioning] = useState(false);

  // Assign Partner User inside Detail Modal
  const [linkUserId, setLinkUserId] = useState('');
  const [linkUserRole, setLinkUserRole] = useState('PARTNER_REP');
  const [linkingUser, setLinkingUser] = useState(false);

  // Deal Registration Review Modal
  const [reviewModalOpen, setReviewModalOpen] = useState(false);
  const [selectedDeal, setSelectedDeal] = useState(null);
  const [reviewDecision, setReviewDecision] = useState('ACCEPT');
  const [protectionDays, setProtectionDays] = useState('90');
  const [reviewNotes, setReviewNotes] = useState('');
  const [reviewingDeal, setReviewingDeal] = useState(false);

  // Product Authorisation Modal
  const [prodModalOpen, setProdModalOpen] = useState(false);
  const [editingPartnerProd, setEditingPartnerProd] = useState(null);
  const [prodForm, setProdForm] = useState({
    partner: '',
    product: '',
    territory: '',
    commission_pct: '10.00',
    valid_from: '',
    valid_to: '',
    status: 'AUTHORISED',
  });
  const [savingProd, setSavingProd] = useState(false);

  // Certification Modal
  const [certModalOpen, setCertModalOpen] = useState(false);
  const [editingCert, setEditingCert] = useState(null);
  const [certForm, setCertForm] = useState({
    partner: '',
    user: '',
    product: '',
    title: '',
    status: 'CERTIFIED',
    certified_at: '',
    expires_at: '',
    notes: '',
  });
  const [savingCert, setSavingCert] = useState(false);

  // Commission action loading
  const [commissionActionId, setCommissionActionId] = useState(null);

  const partnerDialogRef = useDialogA11y(partnerModalOpen, () => setPartnerModalOpen(false));
  const detailDialogRef = useDialogA11y(detailModalOpen, () => setDetailModalOpen(false));
  const reviewDialogRef = useDialogA11y(reviewModalOpen, () => setReviewModalOpen(false));
  const prodDialogRef = useDialogA11y(prodModalOpen, () => setProdModalOpen(false));
  const certDialogRef = useDialogA11y(certModalOpen, () => setCertModalOpen(false));

  const fetchAllPartnerData = useCallback(async () => {
    setLoading(true);
    try {
      const [dashRes, partnersRes, dealsRes, prodsRes, certsRes, commsRes] = await Promise.allSettled([
        partnerApi.getDashboard(),
        partnerApi.getPartners({ page_size: 200 }),
        partnerApi.getDealRegistrations({ page_size: 200 }),
        partnerApi.getPartnerProducts({ page_size: 200 }),
        partnerApi.getCertifications({ page_size: 200 }),
        partnerApi.getCommissions({ page_size: 200 }),
      ]);

      if (dashRes.status === 'fulfilled') {
        setDashboard(dashRes.value?.data || dashRes.value || null);
      }
      if (partnersRes.status === 'fulfilled') {
        setPartners(asArray(partnersRes.value));
      }
      if (dealsRes.status === 'fulfilled') {
        setDealRegs(asArray(dealsRes.value));
      }
      if (prodsRes.status === 'fulfilled') {
        setPartnerProducts(asArray(prodsRes.value));
      }
      if (certsRes.status === 'fulfilled') {
        setCertifications(asArray(certsRes.value));
      }
      if (commsRes.status === 'fulfilled') {
        setCommissions(asArray(commsRes.value));
      }
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to load partner hub data'), 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    fetchAllPartnerData();
    productApi
      .getSimpleProducts()
      .then((data) => setCatalogProducts(Array.isArray(data) ? data : []))
      .catch(() => {});
    userApi
      .getUsers({ page_size: 200 })
      .then((res) => setAllUsers(asArray(res)))
      .catch(() => {});
  }, [fetchAllPartnerData]);

  // Partner Create / Edit Handlers
  const handleOpenCreatePartner = () => {
    setEditingPartner(null);
    setPartnerForm({
      name: '',
      code: '',
      partner_type: 'RESELLER',
      status: 'PROSPECT',
      primary_contact_name: '',
      primary_contact_email: '',
      primary_contact_phone: '',
      territory: '',
      country: '',
      city: '',
      website: '',
      default_commission_pct: '10.00',
      commercial_terms: '',
    });
    setPartnerModalOpen(true);
  };

  const handleOpenEditPartner = (partner) => {
    setEditingPartner(partner);
    setPartnerForm({
      name: partner.name || '',
      code: partner.code || '',
      partner_type: partner.partner_type || 'RESELLER',
      status: partner.status || 'PROSPECT',
      primary_contact_name: partner.primary_contact_name || '',
      primary_contact_email: partner.primary_contact_email || '',
      primary_contact_phone: partner.primary_contact_phone || '',
      territory: partner.territory || '',
      country: partner.country || '',
      city: partner.city || '',
      website: partner.website || '',
      default_commission_pct: partner.default_commission_pct ?? '10.00',
      commercial_terms: partner.commercial_terms || '',
    });
    setPartnerModalOpen(true);
  };

  const handleSavePartner = async (e) => {
    e.preventDefault();
    if (!partnerForm.name.trim()) {
      showToast('Partner name is required.', 'warning');
      return;
    }
    setSavingPartner(true);
    try {
      const payload = {
        name: partnerForm.name.trim(),
        code: partnerForm.code.trim() || undefined,
        partner_type: partnerForm.partner_type,
        primary_contact_name: partnerForm.primary_contact_name.trim(),
        primary_contact_email: partnerForm.primary_contact_email.trim(),
        primary_contact_phone: partnerForm.primary_contact_phone.trim(),
        territory: partnerForm.territory.trim(),
        country: partnerForm.country.trim(),
        city: partnerForm.city.trim(),
        website: partnerForm.website.trim() || '',
        default_commission_pct: parseFloat(partnerForm.default_commission_pct) || 0,
        commercial_terms: partnerForm.commercial_terms.trim(),
      };
      if (editingPartner) {
        await partnerApi.updatePartner(editingPartner.id, payload);
        showToast(`Partner "${payload.name}" updated.`, 'success');
      } else {
        await partnerApi.createPartner(payload);
        showToast(`Partner "${payload.name}" created.`, 'success');
      }
      setPartnerModalOpen(false);
      fetchAllPartnerData();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to save partner'), 'error');
    } finally {
      setSavingPartner(false);
    }
  };

  // Partner Detail Modal & Status Transition
  const handleOpenPartnerDetail = async (partner) => {
    setSelectedPartner(partner);
    const allowedNext = NEXT_STATUS_TRANSITIONS[partner.status] || PARTNER_STATUSES;
    setTransitionTarget(allowedNext[0] || '');
    setDetailModalOpen(true);
    setDetailLoading(true);
    try {
      const [detailRes, usersRes] = await Promise.allSettled([
        partnerApi.getPartnerById(partner.id),
        partnerApi.getPartnerUsers({ partner: partner.id }),
      ]);
      if (detailRes.status === 'fulfilled' && detailRes.value) {
        const full = detailRes.value?.data || detailRes.value;
        setSelectedPartner(full);
      }
      if (usersRes.status === 'fulfilled') {
        setSelectedPartnerUsers(asArray(usersRes.value));
      }
    } catch {
      // keep summary
    } finally {
      setDetailLoading(false);
    }
  };

  const handleTransitionStatus = async (e) => {
    e.preventDefault();
    if (!selectedPartner || !transitionTarget) return;
    setTransitioning(true);
    try {
      const res = await partnerApi.transitionPartnerStatus(selectedPartner.id, {
        status: transitionTarget,
      });
      const updated = res?.data || res;
      showToast(`Partner status updated to ${transitionTarget}.`, 'success');
      setSelectedPartner((prev) => ({ ...prev, ...updated, status: updated?.status || transitionTarget }));
      const nextList = NEXT_STATUS_TRANSITIONS[updated?.status || transitionTarget] || PARTNER_STATUSES;
      setTransitionTarget(nextList[0] || '');
      fetchAllPartnerData();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to transition partner status'), 'error');
    } finally {
      setTransitioning(false);
    }
  };

  const handleLinkPartnerUser = async (e) => {
    e.preventDefault();
    if (!selectedPartner || !linkUserId) return;
    setLinkingUser(true);
    try {
      await partnerApi.createPartnerUser({
        partner: selectedPartner.id,
        user: parseInt(linkUserId, 10),
        role: linkUserRole,
      });
      showToast('Partner user linked successfully.', 'success');
      setLinkUserId('');
      const usersRes = await partnerApi.getPartnerUsers({ partner: selectedPartner.id });
      setSelectedPartnerUsers(asArray(usersRes));
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to link partner user'), 'error');
    } finally {
      setLinkingUser(false);
    }
  };

  const handleUnlinkPartnerUser = async (partnerUserId) => {
    try {
      await partnerApi.deletePartnerUser(partnerUserId);
      showToast('Partner user unlinked.', 'success');
      setSelectedPartnerUsers((prev) => prev.filter((pu) => pu.id !== partnerUserId));
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to remove partner user'), 'error');
    }
  };

  // Deal Registration Review
  const handleOpenReviewDeal = (deal, initialDecision = 'ACCEPT') => {
    setSelectedDeal(deal);
    setReviewDecision(initialDecision);
    setProtectionDays('90');
    setReviewNotes(deal.review_notes || '');
    setReviewModalOpen(true);
  };

  const handleSubmitDealReview = async (e) => {
    e.preventDefault();
    if (!selectedDeal) return;
    setReviewingDeal(true);
    try {
      await partnerApi.reviewDealRegistration(selectedDeal.id, {
        decision: reviewDecision,
        protection_days: reviewDecision === 'ACCEPT' ? (parseInt(protectionDays, 10) || 90) : undefined,
        review_notes: reviewNotes.trim(),
      });
      showToast(
        reviewDecision === 'ACCEPT'
          ? 'Deal registration accepted and lead created!'
          : 'Deal registration rejected.',
        'success'
      );
      setReviewModalOpen(false);
      setSelectedDeal(null);
      fetchAllPartnerData();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to review deal registration'), 'error');
    } finally {
      setReviewingDeal(false);
    }
  };

  // Product Authorisation
  const handleOpenProdModal = (item = null, presetPartnerId = '') => {
    if (item) {
      setEditingPartnerProd(item);
      setProdForm({
        partner: String(item.partner || ''),
        product: String(item.product || ''),
        territory: item.territory || '',
        commission_pct: String(item.commission_pct ?? '10.00'),
        valid_from: item.valid_from || '',
        valid_to: item.valid_to || '',
        status: item.status || 'AUTHORISED',
      });
    } else {
      setEditingPartnerProd(null);
      setProdForm({
        partner: presetPartnerId ? String(presetPartnerId) : (partners[0]?.id ? String(partners[0].id) : ''),
        product: catalogProducts[0]?.id ? String(catalogProducts[0].id) : '',
        territory: '',
        commission_pct: '10.00',
        valid_from: '',
        valid_to: '',
        status: 'AUTHORISED',
      });
    }
    setProdModalOpen(true);
  };

  const handleSavePartnerProduct = async (e) => {
    e.preventDefault();
    if (!prodForm.partner || !prodForm.product) {
      showToast('Please select both Partner and Product.', 'warning');
      return;
    }
    setSavingProd(true);
    try {
      const payload = {
        partner: parseInt(prodForm.partner, 10),
        product: parseInt(prodForm.product, 10),
        territory: prodForm.territory.trim(),
        commission_pct: prodForm.commission_pct !== '' ? parseFloat(prodForm.commission_pct) : null,
        valid_from: prodForm.valid_from || null,
        valid_to: prodForm.valid_to || null,
        status: prodForm.status,
      };
      if (editingPartnerProd) {
        await partnerApi.updatePartnerProduct(editingPartnerProd.id, payload);
        showToast('Product authorisation updated.', 'success');
      } else {
        await partnerApi.createPartnerProduct(payload);
        showToast('Product authorisation assigned.', 'success');
      }
      setProdModalOpen(false);
      fetchAllPartnerData();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to save product authorisation'), 'error');
    } finally {
      setSavingProd(false);
    }
  };

  // Certifications
  const handleOpenCertModal = (item = null, presetPartnerId = '') => {
    if (item) {
      setEditingCert(item);
      setCertForm({
        partner: String(item.partner || ''),
        user: item.user ? String(item.user) : '',
        product: item.product ? String(item.product) : '',
        title: item.title || '',
        status: item.status || 'CERTIFIED',
        certified_at: item.certified_at ? String(item.certified_at).slice(0, 10) : '',
        expires_at: item.expires_at ? String(item.expires_at).slice(0, 10) : '',
        notes: item.notes || '',
      });
    } else {
      setEditingCert(null);
      setCertForm({
        partner: presetPartnerId ? String(presetPartnerId) : (partners[0]?.id ? String(partners[0].id) : ''),
        user: '',
        product: catalogProducts[0]?.id ? String(catalogProducts[0].id) : '',
        title: '',
        status: 'CERTIFIED',
        certified_at: '',
        expires_at: '',
        notes: '',
      });
    }
    setCertModalOpen(true);
  };

  const handleSaveCert = async (e) => {
    e.preventDefault();
    if (!certForm.partner || !certForm.product || !certForm.title.trim()) {
      showToast('Partner, Product, and Certification Title are required.', 'warning');
      return;
    }
    setSavingCert(true);
    try {
      const payload = {
        partner: parseInt(certForm.partner, 10),
        user: certForm.user ? parseInt(certForm.user, 10) : null,
        product: parseInt(certForm.product, 10),
        title: certForm.title.trim(),
        status: certForm.status,
        certified_at: certForm.certified_at || null,
        expires_at: certForm.expires_at || null,
        notes: certForm.notes.trim(),
      };
      if (editingCert) {
        await partnerApi.updateCertification(editingCert.id, payload);
        showToast('Certification updated.', 'success');
      } else {
        await partnerApi.createCertification(payload);
        showToast('Certification recorded.', 'success');
      }
      setCertModalOpen(false);
      fetchAllPartnerData();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to save certification'), 'error');
    } finally {
      setSavingCert(false);
    }
  };

  // Commissions
  const handleApproveCommission = async (comm) => {
    setCommissionActionId(comm.id);
    try {
      await partnerApi.approveCommission(comm.id);
      showToast('Commission approved.', 'success');
      fetchAllPartnerData();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to approve commission'), 'error');
    } finally {
      setCommissionActionId(null);
    }
  };

  const handleMarkCommissionPaid = async (comm) => {
    setCommissionActionId(comm.id);
    try {
      await partnerApi.markCommissionPaid(comm.id);
      showToast('Commission marked as paid.', 'success');
      fetchAllPartnerData();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to mark commission paid'), 'error');
    } finally {
      setCommissionActionId(null);
    }
  };

  // Filtered datasets
  const filteredPartners = partners.filter((p) => {
    const q = search.trim().toLowerCase();
    const matchesSearch =
      !q ||
      (p.name || '').toLowerCase().includes(q) ||
      (p.territory || '').toLowerCase().includes(q) ||
      (p.primary_contact_name || '').toLowerCase().includes(q) ||
      (p.primary_contact_email || '').toLowerCase().includes(q);
    const matchesStatus = !partnerStatusFilter || p.status === partnerStatusFilter;
    return matchesSearch && matchesStatus;
  });

  const filteredDeals = dealRegs.filter((d) => {
    if (!dealStatusFilter) return true;
    return d.status === dealStatusFilter;
  });

  const conflictDeals = dealRegs.filter((d) => d.has_conflict || d.conflict_details);

  const filteredCommissions = commissions.filter((c) => {
    if (!commissionStatusFilter) return true;
    return c.status === commissionStatusFilter;
  });

  // KPI computations with dashboard fallback
  const kpis = dashboard?.kpis || dashboard || {};
  const totalPartnersCount = kpis.total_partners ?? partners.length;
  const activeAuthorisedCount =
    kpis.active_authorised_partners ??
    kpis.active_partners ??
    partners.filter((p) => p.status === 'ACTIVE' || p.status === 'AUTHORISED').length;
  const pendingDealsCount =
    kpis.pending_deal_registrations ??
    dealRegs.filter((d) => ['SUBMITTED', 'CONFLICT_REVIEW'].includes(d.status)).length;
  const conflictAlertsCount = kpis.conflict_alerts ?? conflictDeals.length;
  const partnerPipelineValue =
    kpis.partner_pipeline_value ??
    dealRegs
      .filter((d) => d.status !== 'REJECTED')
      .reduce((acc, d) => acc + (parseFloat(d.expected_value) || 0), 0);
  const totalCommissionsValue =
    kpis.total_commissions ??
    kpis.commissions_total ??
    commissions.reduce((acc, c) => acc + (parseFloat(c.amount ?? c.commission_amount) || 0), 0);

  const selectedPartnerProducts = selectedPartner
    ? partnerProducts.filter((pp) => Number(pp.partner) === Number(selectedPartner.id))
    : [];
  const selectedPartnerCerts = selectedPartner
    ? certifications.filter((c) => Number(c.partner) === Number(selectedPartner.id))
    : [];

  return (
    <div className="partners-page">
      {/* Header */}
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="page-title">
            <Handshake size={26} color="var(--primary)" />
            <span>Partner Management Hub</span>
          </h1>
          <p className="page-subtitle">
            Manage channel partners, lifecycle onboarding, deal registrations, product authorisations, and payouts
          </p>
        </div>

        {canEditPartners && (
          <div className="page-actions">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => handleOpenProdModal()}
            >
              <Package size={16} />
              <span>Assign Product</span>
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleOpenCreatePartner}
            >
              <Plus size={17} />
              <span>New Partner</span>
            </button>
          </div>
        )}
      </div>

      {/* 6-Card KPI Banner */}
      <div className="partner-kpi-grid">
        <div className="kpi-card">
          <div className="kpi-card-header">
            <span className="kpi-label">Total Partners</span>
            <div className="kpi-icon-circle"><Building2 size={18} /></div>
          </div>
          <div className="kpi-value">{totalPartnersCount}</div>
          <div className="kpi-meta">Channel ecosystem</div>
        </div>

        <div className="kpi-card kpi-card-success">
          <div className="kpi-card-header">
            <span className="kpi-label">Active / Authorised</span>
            <div className="kpi-icon-circle" style={{ color: 'var(--success)' }}><ShieldCheck size={18} /></div>
          </div>
          <div className="kpi-value">{activeAuthorisedCount}</div>
          <div className="kpi-meta">Ready to transact</div>
        </div>

        <div className="kpi-card kpi-card-info">
          <div className="kpi-card-header">
            <span className="kpi-label">Pending Deals</span>
            <div className="kpi-icon-circle" style={{ color: 'var(--info)' }}><Clock size={18} /></div>
          </div>
          <div className="kpi-value">{pendingDealsCount}</div>
          <div className="kpi-meta">Awaiting review</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-card-header">
            <span className="kpi-label">Conflict Alerts</span>
            <div className="kpi-icon-circle" style={{ color: 'var(--warning)' }}><AlertTriangle size={18} /></div>
          </div>
          <div className="kpi-value" style={{ color: conflictAlertsCount > 0 ? 'var(--warning)' : undefined }}>
            {conflictAlertsCount}
          </div>
          <div className="kpi-meta">Duplicate / territory checks</div>
        </div>

        <div className="kpi-card kpi-card-success">
          <div className="kpi-card-header">
            <span className="kpi-label">Partner Pipeline</span>
            <div className="kpi-icon-circle" style={{ color: 'var(--primary)' }}><TrendingUp size={18} /></div>
          </div>
          <div className="kpi-value">{formatCurrency(partnerPipelineValue)}</div>
          <div className="kpi-meta">Registered deal value</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-card-header">
            <span className="kpi-label">Commissions</span>
            <div className="kpi-icon-circle" style={{ color: 'var(--accent-purple)' }}><IndianRupee size={18} /></div>
          </div>
          <div className="kpi-value">{formatCurrency(totalCommissionsValue)}</div>
          <div className="kpi-meta">Estimated, approved &amp; paid</div>
        </div>
      </div>

      {/* Global Conflict Warning Banner if conflicts exist */}
      {conflictDeals.length > 0 && activeTab !== 'deals' && (
        <div className="partner-conflict-banner">
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem' }}>
            <AlertTriangle size={20} color="var(--warning)" style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>
              <strong style={{ color: 'var(--text-main)' }}>
                {conflictDeals.length} Deal Registration{conflictDeals.length > 1 ? 's' : ''} Flagged for Potential Conflict
              </strong>
              <p className="text-muted font-sm" style={{ margin: '0.15rem 0 0 0' }}>
                Review overlapping customer domains, phone numbers, or existing CRM leads in the Deal Registrations Queue.
              </p>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setActiveTab('deals')}
          >
            Review Conflicts
          </button>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="tabs-navigation" role="tablist" aria-label="Partner management sections">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'directory'}
          className={`tab-btn ${activeTab === 'directory' ? 'tab-btn-active' : ''}`}
          onClick={() => setActiveTab('directory')}
        >
          <Building2 size={16} />
          <span>Partners Directory</span>
          <span className="tab-badge">{partners.length}</span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'deals'}
          className={`tab-btn ${activeTab === 'deals' ? 'tab-btn-active' : ''}`}
          onClick={() => setActiveTab('deals')}
        >
          <FileCheck2 size={16} />
          <span>Deal Registrations Queue</span>
          <span className="tab-badge">{dealRegs.length}</span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'products-certs'}
          className={`tab-btn ${activeTab === 'products-certs' ? 'tab-btn-active' : ''}`}
          onClick={() => setActiveTab('products-certs')}
        >
          <Award size={16} />
          <span>Product Authorisations &amp; Certifications</span>
          <span className="tab-badge">{partnerProducts.length + certifications.length}</span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'commissions'}
          className={`tab-btn ${activeTab === 'commissions' ? 'tab-btn-active' : ''}`}
          onClick={() => setActiveTab('commissions')}
        >
          <IndianRupee size={16} />
          <span>Commissions &amp; Payouts</span>
          <span className="tab-badge">{commissions.length}</span>
        </button>
      </div>

      {loading ? (
        <LoadingSpinner text="Loading partner hub..." />
      ) : (
        <>
          {/* TAB 1: PARTNERS DIRECTORY */}
          {activeTab === 'directory' && (
            <>
              <div className="filter-toolbar" style={{ marginBottom: 0 }}>
                <SearchBar
                  value={search}
                  onChange={setSearch}
                  placeholder="Search partners by name, territory, or contact..."
                />
                <div className="filter-group">
                  <select
                    className="filter-select"
                    value={partnerStatusFilter}
                    onChange={(e) => setPartnerStatusFilter(e.target.value)}
                    aria-label="Filter partners by status"
                  >
                    <option value="">All Lifecycle Statuses</option>
                    {PARTNER_STATUSES.map((st) => (
                      <option key={st} value={st}>
                        {st}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="table-responsive">
                {filteredPartners.length === 0 ? (
                  <EmptyState
                    icon={Handshake}
                    title="No partners found"
                    message={
                      search || partnerStatusFilter
                        ? 'No partner organisations matched your search or status filter.'
                        : 'Create your first partner organisation to start channel onboarding and deal registration.'
                    }
                    actionLabel={canEditPartners ? 'Add Partner' : undefined}
                    onAction={canEditPartners ? handleOpenCreatePartner : undefined}
                  />
                ) : (
                  <table className="crm-table">
                    <thead>
                      <tr>
                        <th>Partner Organisation</th>
                        <th>Type &amp; Tier</th>
                        <th>Lifecycle Status</th>
                        <th>Primary Contact</th>
                        <th>Territory</th>
                        <th>Default Comm.</th>
                        <th className="table-action-col">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredPartners.map((partner) => (
                        <tr key={partner.id}>
                          <td>
                            <div className="lead-name-cell">
                              <button
                                type="button"
                                onClick={() => handleOpenPartnerDetail(partner)}
                                style={{
                                  background: 'none',
                                  border: 'none',
                                  padding: 0,
                                  textAlign: 'left',
                                  cursor: 'pointer',
                                  color: 'var(--primary)',
                                  fontWeight: 700,
                                }}
                              >
                                {partner.name}
                              </button>
                              {partner.website && (
                                <span className="lead-company-name">{partner.website}</span>
                              )}
                            </div>
                          </td>
                          <td>
                            <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
                              <span className="badge badge-neutral">{partner.partner_type || 'RESELLER'}</span>
                              {partner.code && (
                                <span className="badge badge-purple">{partner.code}</span>
                              )}
                            </div>
                          </td>
                          <td>
                            <span className={`badge ${getStatusBadgeClass(partner.status)}`}>
                              {partner.status}
                            </span>
                          </td>
                          <td>
                            <div className="lead-contact-cell">
                              <span className="font-semibold text-main">
                                {partner.primary_contact_name || '—'}
                              </span>
                              {partner.primary_contact_email && (
                                <span className="contact-item">
                                  <Mail size={12} className="text-dim" />
                                  {partner.primary_contact_email}
                                </span>
                              )}
                            </div>
                          </td>
                          <td>
                            <span className="text-muted font-sm">{partner.territory || 'Global'}</span>
                          </td>
                          <td>
                            <span className="font-semibold" style={{ color: 'var(--primary)' }}>
                              {partner.default_commission_pct ?? 0}%
                            </span>
                          </td>
                          <td className="table-action-col">
                            <div className="action-buttons-group" style={{ justifyContent: 'flex-end' }}>
                              <button
                                type="button"
                                className="icon-action-btn"
                                title="View Partner Details & Lifecycle"
                                onClick={() => handleOpenPartnerDetail(partner)}
                              >
                                <Eye size={15} />
                              </button>
                              {canEditPartners && (
                                <button
                                  type="button"
                                  className="icon-action-btn"
                                  title="Edit Partner"
                                  onClick={() => handleOpenEditPartner(partner)}
                                >
                                  <Edit size={15} />
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </>
          )}

          {/* TAB 2: DEAL REGISTRATIONS QUEUE */}
          {activeTab === 'deals' && (
            <>
              <div className="filter-toolbar" style={{ marginBottom: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                  <FileCheck2 size={18} color="var(--primary)" />
                  <span className="font-semibold">Deal Registration Queue</span>
                </div>
                <div className="filter-group">
                  <select
                    className="filter-select"
                    value={dealStatusFilter}
                    onChange={(e) => setDealStatusFilter(e.target.value)}
                    aria-label="Filter deal registrations by status"
                  >
                    <option value="">All Statuses</option>
                    <option value="SUBMITTED">Submitted</option>
                    <option value="CONFLICT_REVIEW">Conflict Review</option>
                    <option value="ACCEPTED">Accepted</option>
                    <option value="ACTIVE">Active</option>
                    <option value="CONVERTED">Converted</option>
                    <option value="REJECTED">Rejected</option>
                    <option value="EXPIRED">Expired</option>
                  </select>
                </div>
              </div>

              <div className="table-responsive">
                {filteredDeals.length === 0 ? (
                  <EmptyState
                    icon={FileCheck2}
                    title="No deal registrations"
                    message="Partner-submitted deal registrations will appear here for conflict checks and approval."
                  />
                ) : (
                  <table className="crm-table">
                    <thead>
                      <tr>
                        <th>Partner</th>
                        <th>Customer / Prospect</th>
                        <th>Product</th>
                        <th>Expected Value</th>
                        <th>Status &amp; Conflict Check</th>
                        <th>Protection / Lead</th>
                        <th className="table-action-col">Review</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredDeals.map((deal) => {
                        const isPendingReview = ['SUBMITTED', 'CONFLICT_REVIEW'].includes(deal.status);
                        const linkedLeadId = deal.lead;
                        return (
                          <tr key={deal.id}>
                            <td>
                              <div className="lead-name-cell">
                                <span className="font-semibold text-main">
                                  {deal.partner_name || `Partner #${deal.partner}`}
                                </span>
                                {deal.registration_code && (
                                  <span className="lead-company-name">{deal.registration_code}</span>
                                )}
                              </div>
                            </td>
                            <td className="table-truncate-cell">
                              <div className="lead-name-cell">
                                <span className="lead-primary-name">
                                  {deal.customer_name || 'Prospect'}
                                </span>
                                <span className="lead-company-name">
                                  {deal.customer_company || ''}
                                  {deal.customer_email ? ` • ${deal.customer_email}` : ''}
                                </span>
                              </div>
                            </td>
                            <td>
                              <span className="badge badge-neutral">
                                {deal.product_name || (deal.product ? `Product #${deal.product}` : 'General')}
                              </span>
                            </td>
                            <td>
                              <span className="lead-value-cell">
                                {formatCurrency(deal.expected_value)}
                              </span>
                            </td>
                            <td className="table-truncate-cell">
                              <span className={`badge ${getStatusBadgeClass(deal.status)}`}>
                                {deal.status_display || deal.status}
                              </span>
                              {(deal.has_conflict || deal.conflict_details) && (
                                <div className="partner-conflict-inline">
                                  <AlertTriangle size={13} style={{ flexShrink: 0, marginTop: '1px' }} />
                                  <span>
                                    {typeof deal.conflict_details === 'string'
                                      ? deal.conflict_details
                                      : deal.conflict_details?.summary ||
                                        'Potential duplicate or territory conflict detected'}
                                  </span>
                                </div>
                              )}
                            </td>
                            <td>
                              {linkedLeadId ? (
                                <Link
                                  to={`/leads/${linkedLeadId}`}
                                  className="badge badge-success"
                                  style={{ textDecoration: 'none' }}
                                >
                                  <span>{deal.lead_name || `Lead #${linkedLeadId}`}</span>
                                  <ExternalLink size={11} />
                                </Link>
                              ) : deal.protection_expires_at ? (
                                <span className="text-dim font-sm">
                                  Until {formatDate(deal.protection_expires_at)}
                                </span>
                              ) : (
                                <span className="text-dim font-sm">—</span>
                              )}
                            </td>
                            <td className="table-action-col">
                              {isPendingReview && canEditPartners ? (
                                <div className="action-buttons-group" style={{ justifyContent: 'flex-end' }}>
                                  <button
                                    type="button"
                                    className="btn btn-success btn-xs"
                                    onClick={() => handleOpenReviewDeal(deal, 'ACCEPT')}
                                  >
                                    <Check size={13} />
                                    <span>Accept</span>
                                  </button>
                                  <button
                                    type="button"
                                    className="btn btn-danger btn-xs"
                                    onClick={() => handleOpenReviewDeal(deal, 'REJECT')}
                                  >
                                    <Ban size={13} />
                                    <span>Reject</span>
                                  </button>
                                </div>
                              ) : (
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-xs"
                                  onClick={() => handleOpenReviewDeal(deal, deal.status)}
                                >
                                  <Eye size={13} />
                                  <span>Details</span>
                                </button>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                )}
              </div>
            </>
          )}

          {/* TAB 3: PRODUCT AUTHORISATIONS & CERTIFICATIONS */}
          {activeTab === 'products-certs' && (
            <div className="partner-two-col">
              {/* Left: Product Authorisations */}
              <div className="partner-section-card">
                <div className="partner-section-header">
                  <h3 className="partner-section-title">
                    <Package size={18} color="var(--primary)" />
                    <span>Product Authorisations ({partnerProducts.length})</span>
                  </h3>
                  {canEditPartners && (
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => handleOpenProdModal()}
                    >
                      <Plus size={14} />
                      <span>Authorise Product</span>
                    </button>
                  )}
                </div>

                {partnerProducts.length === 0 ? (
                  <EmptyState
                    icon={Package}
                    title="No product authorisations"
                    message="Assign products, territories, and commission rates to authorised partners."
                  />
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
                    {partnerProducts.map((pp) => (
                      <div key={pp.id} className="partner-item-card">
                        <div style={{ minWidth: 0 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                            <strong className="text-main">{pp.partner_name || `Partner #${pp.partner}`}</strong>
                            <ArrowRight size={13} className="text-dim" />
                            <span className="badge badge-primary">{pp.product_name || `Product #${pp.product}`}</span>
                            <span className={`badge ${getStatusBadgeClass(pp.status)}`}>{pp.status}</span>
                          </div>
                          <div className="text-muted font-sm" style={{ marginTop: '0.35rem' }}>
                            Territory: <strong>{pp.territory || 'All'}</strong> • Commission:{' '}
                            <strong style={{ color: 'var(--primary)' }}>
                              {pp.effective_commission_pct ?? pp.commission_pct ?? 0}%
                            </strong>
                            {(pp.valid_from || pp.valid_to) && (
                              <>
                                {' '}• Valid: {pp.valid_from ? formatDate(pp.valid_from) : 'Now'} –{' '}
                                {pp.valid_to ? formatDate(pp.valid_to) : 'Ongoing'}
                              </>
                            )}
                          </div>
                        </div>
                        {canEditPartners && (
                          <button
                            type="button"
                            className="icon-action-btn"
                            title="Edit Product Authorisation"
                            onClick={() => handleOpenProdModal(pp)}
                          >
                            <Edit size={14} />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Right: Certifications */}
              <div className="partner-section-card">
                <div className="partner-section-header">
                  <h3 className="partner-section-title">
                    <Award size={18} color="var(--accent-purple)" />
                    <span>Partner Certifications ({certifications.length})</span>
                  </h3>
                  {canEditPartners && (
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => handleOpenCertModal()}
                    >
                      <Plus size={14} />
                      <span>Add Certification</span>
                    </button>
                  )}
                </div>

                {certifications.length === 0 ? (
                  <EmptyState
                    icon={Award}
                    title="No certifications recorded"
                    message="Track partner technical & sales enablement certifications and expiry dates."
                  />
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
                    {certifications.map((cert) => (
                      <div key={cert.id} className="partner-item-card">
                        <div style={{ minWidth: 0 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                            <strong className="text-main">{cert.title}</strong>
                            <span className={`badge ${getStatusBadgeClass(cert.status)}`}>{cert.status}</span>
                          </div>
                          <div className="text-muted font-sm" style={{ marginTop: '0.35rem' }}>
                            Partner: <strong>{cert.partner_name || `Partner #${cert.partner}`}</strong>
                            {cert.product_name && <> • Product: {cert.product_name}</>}
                            {cert.user_name && <> • Rep: {cert.user_name}</>}
                            {cert.expires_at && <> • Expires: {formatDate(cert.expires_at)}</>}
                          </div>
                        </div>
                        {canEditPartners && (
                          <button
                            type="button"
                            className="icon-action-btn"
                            title="Edit Certification"
                            onClick={() => handleOpenCertModal(cert)}
                          >
                            <Edit size={14} />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 4: COMMISSIONS & PAYOUTS */}
          {activeTab === 'commissions' && (
            <>
              <div className="filter-toolbar" style={{ marginBottom: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                  <IndianRupee size={18} color="var(--primary)" />
                  <span className="font-semibold">Commission Ledger &amp; Payouts</span>
                </div>
                <div className="filter-group">
                  <select
                    className="filter-select"
                    value={commissionStatusFilter}
                    onChange={(e) => setCommissionStatusFilter(e.target.value)}
                    aria-label="Filter commissions by status"
                  >
                    <option value="">All Commission Statuses</option>
                    <option value="ESTIMATED">Estimated</option>
                    <option value="APPROVED">Approved</option>
                    <option value="PAID">Paid</option>
                    <option value="CANCELLED">Cancelled</option>
                  </select>
                </div>
              </div>

              <div className="table-responsive">
                {filteredCommissions.length === 0 ? (
                  <EmptyState
                    icon={IndianRupee}
                    title="No commissions found"
                    message="Commissions are calculated when partner-attributed deals progress or close Won."
                  />
                ) : (
                  <table className="crm-table">
                    <thead>
                      <tr>
                        <th>Partner</th>
                        <th>Lead / Deal</th>
                        <th>Deal Value</th>
                        <th>Rate</th>
                        <th>Commission Amount</th>
                        <th>Status</th>
                        <th>Updated</th>
                        {canEditPartners && <th className="table-action-col">Payout Actions</th>}
                      </tr>
                    </thead>
                    <tbody>
                      {filteredCommissions.map((comm) => {
                        const amount = comm.amount ?? comm.commission_amount ?? 0;
                        const rate = comm.commission_pct ?? comm.rate_pct ?? 0;
                        return (
                          <tr key={comm.id}>
                            <td>
                              <span className="font-semibold text-main">
                                {comm.partner_name || `Partner #${comm.partner}`}
                              </span>
                            </td>
                            <td>
                              {comm.lead ? (
                                <Link to={`/leads/${comm.lead}`} className="lead-primary-name">
                                  {comm.lead_name || `Lead #${comm.lead}`}
                                </Link>
                              ) : (
                                <span>{comm.lead_name || '—'}</span>
                              )}
                            </td>
                            <td>{formatCurrency(comm.deal_value ?? comm.base_amount ?? 0)}</td>
                            <td>{rate}%</td>
                            <td>
                              <span className="lead-value-cell">{formatCurrency(amount)}</span>
                            </td>
                            <td>
                              <span className={`badge ${getStatusBadgeClass(comm.status)}`}>
                                {comm.status}
                              </span>
                            </td>
                            <td>
                              <span className="text-dim font-sm">
                                {formatDate(comm.paid_at || comm.approved_at || comm.updated_at || comm.created_at)}
                              </span>
                            </td>
                            {canEditPartners && (
                              <td className="table-action-col">
                                <div className="action-buttons-group" style={{ justifyContent: 'flex-end' }}>
                                  {comm.status === 'ESTIMATED' && (
                                    <button
                                      type="button"
                                      className="btn btn-primary btn-xs"
                                      disabled={commissionActionId === comm.id}
                                      onClick={() => handleApproveCommission(comm)}
                                    >
                                      <CheckCircle2 size={13} />
                                      <span>Approve</span>
                                    </button>
                                  )}
                                  {comm.status === 'APPROVED' && (
                                    <button
                                      type="button"
                                      className="btn btn-success btn-xs"
                                      disabled={commissionActionId === comm.id}
                                      onClick={() => handleMarkCommissionPaid(comm)}
                                    >
                                      <BadgeCheck size={13} />
                                      <span>Mark Paid</span>
                                    </button>
                                  )}
                                  {comm.status === 'PAID' && (
                                    <span className="text-success font-sm font-semibold">Settled</span>
                                  )}
                                </div>
                              </td>
                            )}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                )}
              </div>
            </>
          )}
        </>
      )}

      {/* CREATE / EDIT PARTNER MODAL */}
      {partnerModalOpen && (
        <div className="modal-backdrop" onClick={() => setPartnerModalOpen(false)}>
          <div
            className="modal-container modal-container-lg"
            ref={partnerDialogRef}
            role="dialog"
            aria-modal="true"
            aria-label={editingPartner ? 'Edit Partner Organisation' : 'Create Partner Organisation'}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <div className="modal-title-row">
                <Handshake size={20} color="var(--primary)" />
                <h3>{editingPartner ? `Edit Partner: ${editingPartner.name}` : 'Create Partner Organisation'}</h3>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setPartnerModalOpen(false)}
                aria-label="Close dialog"
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleSavePartner}>
              <div className="modal-body form-layout">
                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label form-label-required" htmlFor="partner-name">Organisation Name</label>
                    <input
                      id="partner-name"
                      type="text"
                      className="form-control"
                      value={partnerForm.name}
                      onChange={(e) => setPartnerForm({ ...partnerForm, name: e.target.value })}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="partner-code">Partner Code (Auto if blank)</label>
                    <input
                      id="partner-code"
                      type="text"
                      className="form-control"
                      placeholder="e.g. PRT-0001"
                      value={partnerForm.code}
                      onChange={(e) => setPartnerForm({ ...partnerForm, code: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label" htmlFor="partner-type">Partner Type</label>
                    <select
                      id="partner-type"
                      className="form-control"
                      value={partnerForm.partner_type}
                      onChange={(e) => setPartnerForm({ ...partnerForm, partner_type: e.target.value })}
                    >
                      {PARTNER_TYPES.map((t) => (
                        <option key={t.value} value={t.value}>{t.label}</option>
                      ))}
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="partner-territory">Territory / Region</label>
                    <input
                      id="partner-territory"
                      type="text"
                      className="form-control"
                      placeholder="e.g. India West, EMEA, APAC"
                      value={partnerForm.territory}
                      onChange={(e) => setPartnerForm({ ...partnerForm, territory: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label" htmlFor="partner-country">Country</label>
                    <input
                      id="partner-country"
                      type="text"
                      className="form-control"
                      value={partnerForm.country}
                      onChange={(e) => setPartnerForm({ ...partnerForm, country: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="partner-city">City</label>
                    <input
                      id="partner-city"
                      type="text"
                      className="form-control"
                      value={partnerForm.city}
                      onChange={(e) => setPartnerForm({ ...partnerForm, city: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label" htmlFor="partner-contact-name">Primary Contact Name</label>
                    <input
                      id="partner-contact-name"
                      type="text"
                      className="form-control"
                      value={partnerForm.primary_contact_name}
                      onChange={(e) => setPartnerForm({ ...partnerForm, primary_contact_name: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="partner-contact-email">Primary Contact Email</label>
                    <input
                      id="partner-contact-email"
                      type="email"
                      className="form-control"
                      value={partnerForm.primary_contact_email}
                      onChange={(e) => setPartnerForm({ ...partnerForm, primary_contact_email: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label" htmlFor="partner-contact-phone">Primary Contact Phone</label>
                    <input
                      id="partner-contact-phone"
                      type="tel"
                      className="form-control"
                      value={partnerForm.primary_contact_phone}
                      onChange={(e) => setPartnerForm({ ...partnerForm, primary_contact_phone: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="partner-commission">Default Commission (%)</label>
                    <input
                      id="partner-commission"
                      type="number"
                      step="0.01"
                      min="0"
                      max="100"
                      className="form-control"
                      value={partnerForm.default_commission_pct}
                      onChange={(e) => setPartnerForm({ ...partnerForm, default_commission_pct: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="partner-website">Website</label>
                  <input
                    id="partner-website"
                    type="url"
                    className="form-control"
                    placeholder="https://partner.example.com"
                    value={partnerForm.website}
                    onChange={(e) => setPartnerForm({ ...partnerForm, website: e.target.value })}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="partner-terms">Commercial Terms</label>
                  <textarea
                    id="partner-terms"
                    rows={2}
                    className="form-control"
                    value={partnerForm.commercial_terms}
                    onChange={(e) => setPartnerForm({ ...partnerForm, commercial_terms: e.target.value })}
                  />
                </div>
              </div>

              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setPartnerModalOpen(false)} disabled={savingPartner}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={savingPartner}>
                  {savingPartner ? 'Saving...' : editingPartner ? 'Save Changes' : 'Create Partner'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* PARTNER DETAIL & LIFECYCLE MODAL */}
      {detailModalOpen && selectedPartner && (
        <div className="modal-backdrop" onClick={() => setDetailModalOpen(false)}>
          <div
            className="modal-container modal-container-xl"
            ref={detailDialogRef}
            role="dialog"
            aria-modal="true"
            aria-label={`Partner details: ${selectedPartner.name}`}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <div className="modal-title-row">
                <Building2 size={20} color="var(--primary)" />
                <h3>{selectedPartner.name}</h3>
                <span className={`badge ${getStatusBadgeClass(selectedPartner.status)}`}>
                  {selectedPartner.status}
                </span>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setDetailModalOpen(false)}
                aria-label="Close dialog"
              >
                <X size={18} />
              </button>
            </div>

            <div className="modal-body form-layout">
              {/* Lifecycle Stepper */}
              <div>
                <span className="lead-info-label" style={{ display: 'block', marginBottom: '0.45rem' }}>
                  Partner Lifecycle Progression
                </span>
                <div className="partner-lifecycle-track">
                  {LIFECYCLE_FLOW.map((step, idx) => {
                    const currentIdx = LIFECYCLE_FLOW.indexOf(selectedPartner.status);
                    const isActive = selectedPartner.status === step;
                    const isPassed = currentIdx > idx;
                    return (
                      <React.Fragment key={step}>
                        <span className={`partner-lifecycle-step ${isActive ? 'active' : isPassed ? 'passed' : ''}`}>
                          {isPassed && <CheckCircle2 size={12} />}
                          <span>{step}</span>
                        </span>
                        {idx < LIFECYCLE_FLOW.length - 1 && <ArrowRight size={13} className="text-dim" />}
                      </React.Fragment>
                    );
                  })}
                  {(selectedPartner.status === 'SUSPENDED' || selectedPartner.status === 'INACTIVE') && (
                    <span className="partner-lifecycle-step suspended">{selectedPartner.status}</span>
                  )}
                </div>
              </div>

              {/* Status Transition Form */}
              {canEditPartners && (
                <form
                  onSubmit={handleTransitionStatus}
                  style={{
                    display: 'flex',
                    flexWrap: 'wrap',
                    gap: '0.75rem',
                    alignItems: 'flex-end',
                    background: 'var(--bg-surface-elevated)',
                    padding: '0.85rem 1rem',
                    borderRadius: 'var(--radius-md)',
                    border: '1px solid var(--border-subtle)',
                  }}
                >
                  <div className="form-group" style={{ flex: '1 1 200px' }}>
                    <label className="form-label" htmlFor="transition-target">Transition Status To</label>
                    <select
                      id="transition-target"
                      className="form-control"
                      value={transitionTarget}
                      onChange={(e) => setTransitionTarget(e.target.value)}
                    >
                      {(NEXT_STATUS_TRANSITIONS[selectedPartner.status] || PARTNER_STATUSES).map((st) => (
                        <option key={st} value={st}>{st}</option>
                      ))}
                    </select>
                  </div>
                  <button type="submit" className="btn btn-primary" disabled={transitioning || !transitionTarget}>
                    {transitioning ? 'Updating...' : 'Apply Transition'}
                  </button>
                </form>
              )}

              {/* Summary Meta */}
              <div className="form-grid-2">
                <div className="partner-item-card" style={{ flexDirection: 'column', alignItems: 'flex-start' }}>
                  <span className="lead-info-label">Contact &amp; Territory</span>
                  <div className="font-sm" style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
                    <span><strong>{selectedPartner.primary_contact_name || 'No primary contact'}</strong></span>
                    {selectedPartner.primary_contact_email && (
                      <span className="contact-item"><Mail size={12} /> {selectedPartner.primary_contact_email}</span>
                    )}
                    {selectedPartner.primary_contact_phone && (
                      <span className="contact-item"><Phone size={12} /> {selectedPartner.primary_contact_phone}</span>
                    )}
                    <span className="contact-item">
                      <Globe size={12} /> Territory: {selectedPartner.territory || 'Global'}
                      {selectedPartner.city || selectedPartner.country
                        ? ` (${[selectedPartner.city, selectedPartner.country].filter(Boolean).join(', ')})`
                        : ''}
                    </span>
                  </div>
                </div>

                <div className="partner-item-card" style={{ flexDirection: 'column', alignItems: 'flex-start' }}>
                  <span className="lead-info-label">Commercial Terms</span>
                  <div className="font-sm" style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
                    <span>Code: <strong>{selectedPartner.code || '—'}</strong></span>
                    <span>Type: <strong>{selectedPartner.partner_type}</strong></span>
                    <span>Default Commission: <strong style={{ color: 'var(--primary)' }}>{selectedPartner.default_commission_pct ?? 0}%</strong></span>
                  </div>
                </div>
              </div>

              {detailLoading ? (
                <LoadingSpinner text="Loading partner users and entitlements..." />
              ) : (
                <>
                  {/* Partner Users */}
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.5rem' }}>
                      <h4 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                        <UsersIcon size={16} color="var(--primary)" />
                        <span>Partner Portal Users ({selectedPartnerUsers.length})</span>
                      </h4>
                    </div>

                    {canEditPartners && (
                      <form onSubmit={handleLinkPartnerUser} style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.65rem' }}>
                        <select
                          className="form-control"
                          style={{ flex: '2 1 220px' }}
                          value={linkUserId}
                          onChange={(e) => setLinkUserId(e.target.value)}
                        >
                          <option value="">Select PARTNER_USER account to link...</option>
                          {allUsers
                            .filter((u) => u.role === 'PARTNER_USER')
                            .map((u) => (
                              <option key={u.id} value={u.id}>
                                {u.full_name || u.email} ({u.email})
                              </option>
                            ))}
                        </select>
                        <select
                          className="form-control"
                          style={{ flex: '1 1 150px' }}
                          value={linkUserRole}
                          onChange={(e) => setLinkUserRole(e.target.value)}
                        >
                          <option value="PARTNER_ADMIN">Partner Admin</option>
                          <option value="PARTNER_REP">Partner Rep</option>
                        </select>
                        <button type="submit" className="btn btn-secondary btn-sm" disabled={linkingUser || !linkUserId}>
                          <Plus size={14} />
                          <span>{linkingUser ? 'Linking...' : 'Link User'}</span>
                        </button>
                      </form>
                    )}

                    {selectedPartnerUsers.length === 0 ? (
                      <p className="text-dim font-sm" style={{ margin: 0 }}>
                        No portal users linked to this partner yet.
                      </p>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                        {selectedPartnerUsers.map((pu) => (
                          <div key={pu.id} className="partner-item-card">
                            <div>
                              <strong>{pu.user_full_name || pu.user_email || `User #${pu.user}`}</strong>
                              <span className="text-muted font-sm" style={{ marginLeft: '0.5rem' }}>
                                {pu.user_email || ''}
                              </span>
                            </div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                              <span className="badge badge-neutral">{pu.role_display || pu.role || 'PARTNER_REP'}</span>
                              {canEditPartners && (
                                <button
                                  type="button"
                                  className="icon-action-btn icon-action-btn-danger"
                                  onClick={() => handleUnlinkPartnerUser(pu.id)}
                                  title="Unlink user from partner"
                                >
                                  <Trash2 size={13} />
                                </button>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Product Authorisations & Certifications inside Detail Modal */}
                  <div className="partner-two-col">
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                        <h4 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                          <Package size={16} color="var(--primary)" />
                          <span>Authorised Products ({selectedPartnerProducts.length})</span>
                        </h4>
                        {canEditPartners && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-xs"
                            onClick={() => handleOpenProdModal(null, selectedPartner.id)}
                          >
                            + Assign
                          </button>
                        )}
                      </div>
                      {selectedPartnerProducts.length === 0 ? (
                        <p className="text-dim font-sm">No products authorised yet.</p>
                      ) : (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                          {selectedPartnerProducts.map((pp) => (
                            <div key={pp.id} className="partner-item-card">
                              <div>
                                <strong>{pp.product_name || `Product #${pp.product}`}</strong>
                                <div className="text-dim font-sm">
                                  {pp.territory || 'All territories'} • {pp.commission_pct ?? 0}%
                                </div>
                              </div>
                              <span className={`badge ${getStatusBadgeClass(pp.status)}`}>{pp.status}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                        <h4 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                          <Award size={16} color="var(--accent-purple)" />
                          <span>Certifications ({selectedPartnerCerts.length})</span>
                        </h4>
                        {canEditPartners && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-xs"
                            onClick={() => handleOpenCertModal(null, selectedPartner.id)}
                          >
                            + Add
                          </button>
                        )}
                      </div>
                      {selectedPartnerCerts.length === 0 ? (
                        <p className="text-dim font-sm">No certifications recorded.</p>
                      ) : (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                          {selectedPartnerCerts.map((c) => (
                            <div key={c.id} className="partner-item-card">
                              <div>
                                <strong>{c.title || c.name}</strong>
                                {c.expires_at && (
                                  <div className="text-dim font-sm">Expires {formatDate(c.expires_at)}</div>
                                )}
                              </div>
                              <span className={`badge ${getStatusBadgeClass(c.status)}`}>{c.status}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </>
              )}
            </div>

            <div className="modal-footer">
              <button type="button" className="btn btn-secondary" onClick={() => setDetailModalOpen(false)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* DEAL REGISTRATION REVIEW MODAL */}
      {reviewModalOpen && selectedDeal && (
        <div className="modal-backdrop" onClick={() => setReviewModalOpen(false)}>
          <div
            className="modal-container"
            ref={reviewDialogRef}
            role="dialog"
            aria-modal="true"
            aria-label="Review Deal Registration"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <div className="modal-title-row">
                <FileCheck2 size={20} color="var(--primary)" />
                <h3>Review Deal Registration</h3>
              </div>
              <button type="button" className="modal-close-btn" onClick={() => setReviewModalOpen(false)} aria-label="Close">
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleSubmitDealReview}>
              <div className="modal-body form-layout">
                <div className="partner-item-card" style={{ flexDirection: 'column', alignItems: 'flex-start' }}>
                  <div className="font-semibold text-main">
                    {selectedDeal.customer_name} {selectedDeal.customer_company ? `(${selectedDeal.customer_company})` : ''}
                  </div>
                  <div className="text-muted font-sm">
                    Partner: <strong>{selectedDeal.partner_name || `#${selectedDeal.partner}`}</strong> • Value:{' '}
                    <strong>{formatCurrency(selectedDeal.expected_value)}</strong>
                  </div>
                  {selectedDeal.evidence && (
                    <div className="text-dim font-sm" style={{ marginTop: '0.35rem' }}>
                      Evidence: {selectedDeal.evidence}
                    </div>
                  )}
                </div>

                {(selectedDeal.has_conflict || selectedDeal.conflict_details) && (
                  <div className="partner-conflict-banner">
                    <div style={{ display: 'flex', gap: '0.6rem', alignItems: 'flex-start' }}>
                      <AlertTriangle size={18} color="var(--warning)" style={{ flexShrink: 0, marginTop: '2px' }} />
                      <div className="font-sm">
                        <strong>Conflict Warning:</strong>{' '}
                        {typeof selectedDeal.conflict_details === 'string'
                          ? selectedDeal.conflict_details
                          : selectedDeal.conflict_details?.summary ||
                            JSON.stringify(selectedDeal.conflict_details)}
                      </div>
                    </div>
                  </div>
                )}

                {['SUBMITTED', 'CONFLICT_REVIEW'].includes(selectedDeal.status) ? (
                  <>
                    <div className="form-grid-2">
                      <div className="form-group">
                        <label className="form-label" htmlFor="deal-decision">Decision</label>
                        <select
                          id="deal-decision"
                          className="form-control"
                          value={reviewDecision}
                          onChange={(e) => setReviewDecision(e.target.value)}
                        >
                          <option value="ACCEPT">Accept &amp; Create Lead</option>
                          <option value="REJECT">Reject Registration</option>
                        </select>
                      </div>
                      {reviewDecision === 'ACCEPT' && (
                        <div className="form-group">
                          <label className="form-label" htmlFor="deal-protection-days">Protection Days</label>
                          <input
                            id="deal-protection-days"
                            type="number"
                            min="1"
                            max="365"
                            className="form-control"
                            value={protectionDays}
                            onChange={(e) => setProtectionDays(e.target.value)}
                          />
                        </div>
                      )}
                    </div>

                    <div className="form-group">
                      <label className="form-label" htmlFor="deal-review-notes">Review Notes</label>
                      <textarea
                        id="deal-review-notes"
                        rows={3}
                        className="form-control"
                        placeholder="Decision rationale, conflict resolution notes..."
                        value={reviewNotes}
                        onChange={(e) => setReviewNotes(e.target.value)}
                      />
                    </div>
                  </>
                ) : (
                  <div className="font-sm text-muted">
                    Status: <span className={`badge ${getStatusBadgeClass(selectedDeal.status)}`}>{selectedDeal.status_display || selectedDeal.status}</span>
                    {selectedDeal.review_notes && (
                      <p style={{ marginTop: '0.5rem' }}>Review Notes: {selectedDeal.review_notes}</p>
                    )}
                  </div>
                )}
              </div>

              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setReviewModalOpen(false)}>
                  Close
                </button>
                {['SUBMITTED', 'CONFLICT_REVIEW'].includes(selectedDeal.status) && (
                  <button
                    type="submit"
                    className={reviewDecision === 'ACCEPT' ? 'btn btn-success' : 'btn btn-danger'}
                    disabled={reviewingDeal}
                  >
                    {reviewingDeal
                      ? 'Submitting...'
                      : reviewDecision === 'ACCEPT'
                      ? 'Confirm Accept'
                      : 'Confirm Reject'}
                  </button>
                )}
              </div>
            </form>
          </div>
        </div>
      )}

      {/* PRODUCT AUTHORISATION MODAL */}
      {prodModalOpen && (
        <div className="modal-backdrop" onClick={() => setProdModalOpen(false)}>
          <div
            className="modal-container"
            ref={prodDialogRef}
            role="dialog"
            aria-modal="true"
            aria-label="Partner Product Authorisation"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <div className="modal-title-row">
                <Package size={20} color="var(--primary)" />
                <h3>{editingPartnerProd ? 'Update Product Authorisation' : 'Assign Authorised Product'}</h3>
              </div>
              <button type="button" className="modal-close-btn" onClick={() => setProdModalOpen(false)} aria-label="Close">
                <X size={18} />
              </button>
            </div>
            <form onSubmit={handleSavePartnerProduct}>
              <div className="modal-body form-layout">
                <div className="form-group">
                  <label className="form-label form-label-required" htmlFor="pp-partner">Partner Organisation</label>
                  <select
                    id="pp-partner"
                    className="form-control"
                    value={prodForm.partner}
                    onChange={(e) => setProdForm({ ...prodForm, partner: e.target.value })}
                    required
                  >
                    <option value="">Select Partner</option>
                    {partners.map((p) => (
                      <option key={p.id} value={p.id}>{p.name} ({p.status})</option>
                    ))}
                  </select>
                </div>

                <div className="form-group">
                  <label className="form-label form-label-required" htmlFor="pp-product">Product</label>
                  <select
                    id="pp-product"
                    className="form-control"
                    value={prodForm.product}
                    onChange={(e) => setProdForm({ ...prodForm, product: e.target.value })}
                    required
                  >
                    <option value="">Select Product</option>
                    {catalogProducts.map((p) => (
                      <option key={p.id} value={p.id}>{p.name} ({p.code})</option>
                    ))}
                  </select>
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label" htmlFor="pp-territory">Territory</label>
                    <input
                      id="pp-territory"
                      type="text"
                      className="form-control"
                      placeholder="e.g. South India"
                      value={prodForm.territory}
                      onChange={(e) => setProdForm({ ...prodForm, territory: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="pp-comm">Commission (%)</label>
                    <input
                      id="pp-comm"
                      type="number"
                      step="0.01"
                      min="0"
                      max="100"
                      className="form-control"
                      value={prodForm.commission_pct}
                      onChange={(e) => setProdForm({ ...prodForm, commission_pct: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label" htmlFor="pp-from">Valid From</label>
                    <input
                      id="pp-from"
                      type="date"
                      className="form-control"
                      value={prodForm.valid_from}
                      onChange={(e) => setProdForm({ ...prodForm, valid_from: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="pp-to">Valid To</label>
                    <input
                      id="pp-to"
                      type="date"
                      className="form-control"
                      value={prodForm.valid_to}
                      onChange={(e) => setProdForm({ ...prodForm, valid_to: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="pp-status">Authorisation Status</label>
                  <select
                    id="pp-status"
                    className="form-control"
                    value={prodForm.status}
                    onChange={(e) => setProdForm({ ...prodForm, status: e.target.value })}
                  >
                    <option value="PENDING">Pending</option>
                    <option value="AUTHORISED">Authorised</option>
                    <option value="CERTIFIED">Certified</option>
                    <option value="SUSPENDED">Suspended</option>
                    <option value="EXPIRED">Expired</option>
                  </select>
                </div>
              </div>
              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setProdModalOpen(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={savingProd}>
                  {savingProd ? 'Saving...' : 'Save Authorisation'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* CERTIFICATION MODAL */}
      {certModalOpen && (
        <div className="modal-backdrop" onClick={() => setCertModalOpen(false)}>
          <div
            className="modal-container"
            ref={certDialogRef}
            role="dialog"
            aria-modal="true"
            aria-label="Partner Certification"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <div className="modal-title-row">
                <Award size={20} color="var(--accent-purple)" />
                <h3>{editingCert ? 'Update Certification' : 'Add Partner Certification'}</h3>
              </div>
              <button type="button" className="modal-close-btn" onClick={() => setCertModalOpen(false)} aria-label="Close">
                <X size={18} />
              </button>
            </div>
            <form onSubmit={handleSaveCert}>
              <div className="modal-body form-layout">
                <div className="form-group">
                  <label className="form-label form-label-required" htmlFor="cert-partner">Partner Organisation</label>
                  <select
                    id="cert-partner"
                    className="form-control"
                    value={certForm.partner}
                    onChange={(e) => setCertForm({ ...certForm, partner: e.target.value })}
                    required
                  >
                    <option value="">Select Partner</option>
                    {partners.map((p) => (
                      <option key={p.id} value={p.id}>{p.name}</option>
                    ))}
                  </select>
                </div>

                <div className="form-group">
                  <label className="form-label form-label-required" htmlFor="cert-title">Certification Title</label>
                  <input
                    id="cert-title"
                    type="text"
                    className="form-control"
                    placeholder="e.g. Certified Solutions Architect"
                    value={certForm.title}
                    onChange={(e) => setCertForm({ ...certForm, title: e.target.value })}
                    required
                  />
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label form-label-required" htmlFor="cert-product">Product</label>
                    <select
                      id="cert-product"
                      className="form-control"
                      value={certForm.product}
                      onChange={(e) => setCertForm({ ...certForm, product: e.target.value })}
                      required
                    >
                      <option value="">Select Product</option>
                      {catalogProducts.map((p) => (
                        <option key={p.id} value={p.id}>{p.name} ({p.code})</option>
                      ))}
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="cert-user">Partner Rep (Optional)</label>
                    <select
                      id="cert-user"
                      className="form-control"
                      value={certForm.user}
                      onChange={(e) => setCertForm({ ...certForm, user: e.target.value })}
                    >
                      <option value="">Organisation-Wide</option>
                      {allUsers
                        .filter((u) => u.role === 'PARTNER_USER')
                        .map((u) => (
                          <option key={u.id} value={u.id}>{u.full_name || u.email}</option>
                        ))}
                    </select>
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label" htmlFor="cert-issued">Certified Date</label>
                    <input
                      id="cert-issued"
                      type="date"
                      className="form-control"
                      value={certForm.certified_at}
                      onChange={(e) => setCertForm({ ...certForm, certified_at: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="cert-expires">Expiry Date</label>
                    <input
                      id="cert-expires"
                      type="date"
                      className="form-control"
                      value={certForm.expires_at}
                      onChange={(e) => setCertForm({ ...certForm, expires_at: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="cert-status">Status</label>
                  <select
                    id="cert-status"
                    className="form-control"
                    value={certForm.status}
                    onChange={(e) => setCertForm({ ...certForm, status: e.target.value })}
                  >
                    <option value="NOT_STARTED">Not Started</option>
                    <option value="IN_PROGRESS">In Progress</option>
                    <option value="CERTIFIED">Certified</option>
                    <option value="EXPIRED">Expired</option>
                  </select>
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="cert-notes">Notes</label>
                  <textarea
                    id="cert-notes"
                    rows={2}
                    className="form-control"
                    value={certForm.notes}
                    onChange={(e) => setCertForm({ ...certForm, notes: e.target.value })}
                  />
                </div>
              </div>
              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setCertModalOpen(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={savingCert}>
                  {savingCert ? 'Saving...' : 'Save Certification'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default Partners;
