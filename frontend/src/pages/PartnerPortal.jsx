import React, { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { partnerApi } from '../api/partnerApi';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { useDialogA11y } from '../hooks/useDialogA11y';
import { formatCurrency, formatDate, getInitials } from '../utils/formatters';
import { extractErrorMessage } from '../utils/validation';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { EmptyState } from '../components/EmptyState';
import {
  Handshake,
  Plus,
  FileCheck2,
  CheckCircle2,
  Trophy,
  TrendingUp,
  IndianRupee,
  Package,
  Award,
  AlertTriangle,
  ExternalLink,
  ShieldCheck,
  Globe,
  Clock,
  X,
} from 'lucide-react';

const asArray = (val) => {
  if (Array.isArray(val)) return val;
  if (Array.isArray(val?.results)) return val.results;
  if (Array.isArray(val?.data)) return val.data;
  return [];
};

const getStatusBadgeClass = (status) => {
  switch ((status || '').toUpperCase()) {
    case 'ACTIVE':
    case 'AUTHORISED':
    case 'ACCEPTED':
    case 'CONVERTED':
    case 'APPROVED':
    case 'PAID':
    case 'CERTIFIED':
      return 'badge-success';
    case 'PENDING':
    case 'CONFLICT_REVIEW':
    case 'ESTIMATED':
    case 'NOT_STARTED':
      return 'partner-warning-badge';
    case 'SUBMITTED':
    case 'IN_PROGRESS':
      return 'badge-primary';
    case 'REJECTED':
    case 'EXPIRED':
    case 'CANCELLED':
    case 'SUSPENDED':
      return 'badge-danger';
    default:
      return 'badge-neutral';
  }
};

export const PartnerPortal = () => {
  const { user } = useAuth();
  const { showToast } = useToast();

  const [loading, setLoading] = useState(true);
  const [summary, setSummary] = useState(null);
  const [dealRegs, setDealRegs] = useState([]);
  const [authorisedProducts, setAuthorisedProducts] = useState([]);
  const [certifications, setCertifications] = useState([]);
  const [commissions, setCommissions] = useState([]);

  // Register New Deal Modal
  const [dealModalOpen, setDealModalOpen] = useState(false);
  const [submittingDeal, setSubmittingDeal] = useState(false);
  const [dealForm, setDealForm] = useState({
    product: '',
    customer_name: '',
    customer_company: '',
    customer_email: '',
    customer_phone: '',
    territory: '',
    expected_value: '',
    expected_close_date: '',
    evidence: '',
  });

  const dealDialogRef = useDialogA11y(dealModalOpen, () => setDealModalOpen(false));

  const fetchPortalData = useCallback(async () => {
    setLoading(true);
    try {
      const [summaryRes, dealsRes, prodsRes, certsRes, commsRes] = await Promise.allSettled([
        partnerApi.getPortalSummary(),
        partnerApi.getDealRegistrations({ page_size: 100 }),
        partnerApi.getPartnerProducts({ page_size: 100 }),
        partnerApi.getCertifications({ page_size: 100 }),
        partnerApi.getCommissions({ page_size: 100 }),
      ]);

      const summaryData = summaryRes.status === 'fulfilled' ? (summaryRes.value?.data || summaryRes.value) : null;
      setSummary(summaryData);

      setDealRegs(
        dealsRes.status === 'fulfilled'
          ? asArray(dealsRes.value)
          : asArray(summaryData?.deal_registrations)
      );
      setAuthorisedProducts(
        prodsRes.status === 'fulfilled'
          ? asArray(prodsRes.value)
          : asArray(summaryData?.authorised_products)
      );
      setCertifications(
        certsRes.status === 'fulfilled'
          ? asArray(certsRes.value)
          : asArray(summaryData?.certifications)
      );
      setCommissions(
        commsRes.status === 'fulfilled'
          ? asArray(commsRes.value)
          : asArray(summaryData?.commissions)
      );
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to load Partner Portal'), 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    fetchPortalData();
  }, [fetchPortalData]);

  const handleOpenRegisterDeal = (presetProductId = '') => {
    const activeProds = authorisedProducts.filter(
      (p) => p.status === 'AUTHORISED' || p.status === 'CERTIFIED' || !p.status
    );
    setDealForm({
      product: presetProductId || (activeProds[0]?.product ? String(activeProds[0].product) : ''),
      customer_name: '',
      customer_company: '',
      customer_email: '',
      customer_phone: '',
      territory: summary?.partner?.territory || '',
      expected_value: '',
      expected_close_date: '',
      evidence: '',
    });
    setDealModalOpen(true);
  };

  const handleRegisterDeal = async (e) => {
    e.preventDefault();
    if (!dealForm.product) {
      showToast('Please select an authorised product.', 'warning');
      return;
    }
    if (!dealForm.customer_name.trim()) {
      showToast('Customer contact name is required.', 'warning');
      return;
    }
    if (!dealForm.customer_email.trim() && !dealForm.customer_phone.trim()) {
      showToast('Please provide customer email or phone number.', 'warning');
      return;
    }
    setSubmittingDeal(true);
    try {
      const payload = {
        product: parseInt(dealForm.product, 10),
        customer_name: dealForm.customer_name.trim(),
        customer_company: dealForm.customer_company.trim(),
        customer_email: dealForm.customer_email.trim() || null,
        customer_phone: dealForm.customer_phone.trim(),
        territory: dealForm.territory.trim(),
        expected_value: parseFloat(dealForm.expected_value) || 0,
        expected_close_date: dealForm.expected_close_date || null,
        evidence: dealForm.evidence.trim(),
      };
      const res = await partnerApi.createDealRegistration(payload);
      const created = res?.data || res;
      if (created?.has_conflict || created?.status === 'CONFLICT_REVIEW') {
        showToast('Deal registered and flagged for conflict review by Partner Manager.', 'warning');
      } else {
        showToast('Deal registration submitted successfully!', 'success');
      }
      setDealModalOpen(false);
      fetchPortalData();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to submit deal registration'), 'error');
    } finally {
      setSubmittingDeal(false);
    }
  };

  const partnerInfo = summary?.partner || {};
  const partnerName =
    partnerInfo.name ||
    user?.partner_name ||
    'Partner Workspace';
  const partnerCode = partnerInfo.code || user?.partner_code || '';
  const partnerType = partnerInfo.partner_type || '';
  const partnerStatus = partnerInfo.status || 'ACTIVE';
  const partnerTerritory = partnerInfo.territory || 'Global';

  const kpis = summary?.kpis || summary || {};
  const registeredDealsCount = kpis.total_registrations ?? dealRegs.length;
  const acceptedDealsCount =
    kpis.accepted_registrations ??
    dealRegs.filter((d) => ['ACCEPTED', 'ACTIVE', 'CONVERTED'].includes(d.status)).length;
  const wonDealsCount = kpis.won_leads ?? 0;
  const pipelineValue =
    kpis.pipeline_value ??
    dealRegs
      .filter((d) => d.status !== 'REJECTED')
      .reduce((acc, d) => acc + (parseFloat(d.expected_value) || 0), 0);
  const commissionTotal =
    kpis.commission_total ??
    commissions.reduce((acc, c) => acc + (parseFloat(c.commission_amount ?? c.amount) || 0), 0);

  if (loading) {
    return <LoadingSpinner text="Loading Partner Portal..." />;
  }

  return (
    <div className="partner-portal-page">
      {/* Partner Header Banner */}
      <div className="partner-portal-banner">
        <div className="partner-portal-identity">
          <div className="partner-portal-avatar">{getInitials(partnerName)}</div>
          <div style={{ minWidth: 0 }}>
            <h1 className="page-title" style={{ fontSize: '1.5rem', margin: 0 }}>
              <span>{partnerName}</span>
            </h1>
            <div className="partner-portal-meta">
              <span className={`badge ${getStatusBadgeClass(partnerStatus)}`}>
                <ShieldCheck size={12} />
                <span>{partnerStatus}</span>
              </span>
              {partnerCode && <span className="badge badge-purple">{partnerCode}</span>}
              {partnerType && <span className="badge badge-neutral">{partnerType}</span>}
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                <Globe size={13} />
                <span>{partnerTerritory}</span>
              </span>
            </div>
          </div>
        </div>

        <div className="page-actions">
          <Link to="/leads" className="btn btn-secondary">
            <span>View My Leads</span>
          </Link>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => handleOpenRegisterDeal()}
          >
            <Plus size={17} />
            <span>Register New Deal</span>
          </button>
        </div>
      </div>

      {/* 5-Card KPI Strip */}
      <div className="partner-kpi-grid cols-5">
        <div className="kpi-card">
          <div className="kpi-card-header">
            <span className="kpi-label">Registered Deals</span>
            <div className="kpi-icon-circle"><FileCheck2 size={18} /></div>
          </div>
          <div className="kpi-value">{registeredDealsCount}</div>
          <div className="kpi-meta">Total submissions</div>
        </div>

        <div className="kpi-card kpi-card-info">
          <div className="kpi-card-header">
            <span className="kpi-label">Accepted</span>
            <div className="kpi-icon-circle" style={{ color: 'var(--info)' }}><CheckCircle2 size={18} /></div>
          </div>
          <div className="kpi-value">{acceptedDealsCount}</div>
          <div className="kpi-meta">Protected opportunities</div>
        </div>

        <div className="kpi-card kpi-card-success">
          <div className="kpi-card-header">
            <span className="kpi-label">Won Deals</span>
            <div className="kpi-icon-circle" style={{ color: 'var(--success)' }}><Trophy size={18} /></div>
          </div>
          <div className="kpi-value">{wonDealsCount}</div>
          <div className="kpi-meta">Closed Won</div>
        </div>

        <div className="kpi-card kpi-card-success">
          <div className="kpi-card-header">
            <span className="kpi-label">Pipeline Value</span>
            <div className="kpi-icon-circle" style={{ color: 'var(--primary)' }}><TrendingUp size={18} /></div>
          </div>
          <div className="kpi-value">{formatCurrency(pipelineValue)}</div>
          <div className="kpi-meta">Active deal pipeline</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-card-header">
            <span className="kpi-label">Commission</span>
            <div className="kpi-icon-circle" style={{ color: 'var(--accent-purple)' }}><IndianRupee size={18} /></div>
          </div>
          <div className="kpi-value">{formatCurrency(commissionTotal)}</div>
          <div className="kpi-meta">Earned &amp; estimated</div>
        </div>
      </div>

      {/* Deal Registrations Table */}
      <div className="partner-section-card">
        <div className="partner-section-header">
          <h2 className="partner-section-title">
            <Handshake size={18} color="var(--primary)" />
            <span>Deal Registrations ({dealRegs.length})</span>
          </h2>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => handleOpenRegisterDeal()}
          >
            <Plus size={14} />
            <span>Register Deal</span>
          </button>
        </div>

        <div className="table-responsive embedded">
          {dealRegs.length === 0 ? (
            <EmptyState
              icon={FileCheck2}
              title="No deal registrations yet"
              message="Register your prospective customer deals to lock in territory protection and track review status."
              actionLabel="Register First Deal"
              onAction={() => handleOpenRegisterDeal()}
            />
          ) : (
            <table className="crm-table">
              <thead>
                <tr>
                  <th>Customer / Company</th>
                  <th>Product</th>
                  <th>Expected Value</th>
                  <th>Status</th>
                  <th>Protection Expiry</th>
                  <th>Linked Lead</th>
                </tr>
              </thead>
              <tbody>
                {dealRegs.map((deal) => {
                  const linkedLeadId = deal.lead;
                  return (
                    <tr key={deal.id}>
                      <td className="table-truncate-cell">
                        <div className="lead-name-cell">
                          <span className="lead-primary-name">{deal.customer_name}</span>
                          <span className="lead-company-name">
                            {deal.registration_code ? `${deal.registration_code} • ` : ''}
                            {deal.customer_company || deal.customer_email || deal.customer_phone || '—'}
                          </span>
                        </div>
                      </td>
                      <td>
                        <span className="badge badge-neutral">
                          {deal.product_name || (deal.product ? `Product #${deal.product}` : 'General')}
                        </span>
                      </td>
                      <td>
                        <span className="lead-value-cell">{formatCurrency(deal.expected_value)}</span>
                      </td>
                      <td>
                        <span className={`badge ${getStatusBadgeClass(deal.status)}`}>
                          {deal.status_display || deal.status}
                        </span>
                        {(deal.has_conflict || deal.status === 'CONFLICT_REVIEW') && (
                          <div className="partner-conflict-inline">
                            <AlertTriangle size={12} style={{ flexShrink: 0, marginTop: '1px' }} />
                            <span>{deal.conflict_details?.summary || 'Under conflict review'}</span>
                          </div>
                        )}
                      </td>
                      <td>
                        {deal.protection_expires_at ? (
                          <span className="text-main font-sm" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                            <Clock size={12} className="text-dim" />
                            {formatDate(deal.protection_expires_at)}
                          </span>
                        ) : (
                          <span className="text-dim font-sm">—</span>
                        )}
                      </td>
                      <td>
                        {linkedLeadId ? (
                          <Link
                            to={`/leads/${linkedLeadId}`}
                            className="badge badge-success"
                            style={{ textDecoration: 'none' }}
                          >
                            <span>{deal.lead_name || `View Lead #${linkedLeadId}`}</span>
                            <ExternalLink size={11} />
                          </Link>
                        ) : (
                          <span className="text-dim font-sm">Pending acceptance</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Bottom 2-Column Grid: Authorised Products + Certifications & Commissions */}
      <div className="partner-two-col">
        {/* Authorised Products & Territory */}
        <div className="partner-section-card">
          <div className="partner-section-header">
            <h3 className="partner-section-title">
              <Package size={18} color="var(--primary)" />
              <span>Authorised Products &amp; Territory ({authorisedProducts.length})</span>
            </h3>
          </div>

          {authorisedProducts.length === 0 ? (
            <EmptyState
              icon={Package}
              title="No authorised products"
              message="Contact your Partner Manager to authorise products and territories for your organisation."
            />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
              {authorisedProducts.map((pp) => (
                <div key={pp.id} className="partner-item-card">
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                      <strong className="text-main">{pp.product_name || `Product #${pp.product}`}</strong>
                      <span className={`badge ${getStatusBadgeClass(pp.status)}`}>{pp.status || 'ACTIVE'}</span>
                    </div>
                    <div className="text-muted font-sm" style={{ marginTop: '0.3rem' }}>
                      Territory: <strong>{pp.territory || 'Global'}</strong> • Commission:{' '}
                      <strong style={{ color: 'var(--primary)' }}>
                        {pp.effective_commission_pct ?? pp.commission_pct ?? 0}%
                      </strong>
                      {pp.valid_to && <> • Valid until {formatDate(pp.valid_to)}</>}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-xs"
                    onClick={() => handleOpenRegisterDeal(String(pp.product || ''))}
                  >
                    Register Deal
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Certifications & Commissions Summary */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          <div className="partner-section-card">
            <div className="partner-section-header">
              <h3 className="partner-section-title">
                <Award size={18} color="var(--accent-purple)" />
                <span>Certifications ({certifications.length})</span>
              </h3>
            </div>
            {certifications.length === 0 ? (
              <p className="text-dim font-sm" style={{ margin: 0 }}>
                No active certifications recorded for your organisation yet.
              </p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
                {certifications.map((c) => (
                  <div key={c.id} className="partner-item-card">
                    <div>
                      <strong>{c.title}</strong>
                      <div className="text-dim font-sm">
                        {c.product_name ? `${c.product_name} • ` : ''}
                        {c.expires_at ? `Expires ${formatDate(c.expires_at)}` : 'Valid'}
                      </div>
                    </div>
                    <span className={`badge ${getStatusBadgeClass(c.status)}`}>{c.status}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="partner-section-card">
            <div className="partner-section-header">
              <h3 className="partner-section-title">
                <IndianRupee size={18} color="var(--primary)" />
                <span>Commissions Summary ({commissions.length})</span>
              </h3>
            </div>
            {commissions.length === 0 ? (
              <p className="text-dim font-sm" style={{ margin: 0 }}>
                Commissions will appear here once registered deals progress or close Won.
              </p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
                {commissions.slice(0, 6).map((c) => (
                  <div key={c.id} className="partner-item-card">
                    <div>
                      <strong>{c.lead_name || `Deal #${c.lead || c.id}`}</strong>
                      <div className="text-dim font-sm">
                        Rate: {c.commission_pct ?? 0}% • {formatDate(c.updated_at || c.created_at)}
                      </div>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <span className="lead-value-cell">
                        {formatCurrency(c.amount ?? c.commission_amount ?? 0)}
                      </span>
                      <span className={`badge ${getStatusBadgeClass(c.status)}`}>{c.status}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* REGISTER NEW DEAL MODAL */}
      {dealModalOpen && (
        <div className="modal-backdrop" onClick={() => setDealModalOpen(false)}>
          <div
            className="modal-container modal-container-lg"
            ref={dealDialogRef}
            role="dialog"
            aria-modal="true"
            aria-label="Register New Deal"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <div className="modal-title-row">
                <FileCheck2 size={20} color="var(--primary)" />
                <h3>Register New Deal</h3>
              </div>
              <button type="button" className="modal-close-btn" onClick={() => setDealModalOpen(false)} aria-label="Close">
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleRegisterDeal}>
              <div className="modal-body form-layout">
                <div className="form-group">
                  <label className="form-label form-label-required" htmlFor="reg-product">Authorised Product</label>
                  <select
                    id="reg-product"
                    className="form-control"
                    value={dealForm.product}
                    onChange={(e) => setDealForm({ ...dealForm, product: e.target.value })}
                    required
                  >
                    <option value="">Select Authorised Product</option>
                    {authorisedProducts.map((pp) => (
                      <option key={pp.id} value={pp.product}>
                        {pp.product_name || `Product #${pp.product}`} ({pp.territory || 'All'} • {pp.effective_commission_pct ?? pp.commission_pct ?? 0}%)
                      </option>
                    ))}
                  </select>
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label form-label-required" htmlFor="reg-cust-name">Customer Contact Name</label>
                    <input
                      id="reg-cust-name"
                      type="text"
                      className="form-control"
                      placeholder="e.g. Priya Nair"
                      value={dealForm.customer_name}
                      onChange={(e) => setDealForm({ ...dealForm, customer_name: e.target.value })}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="reg-company">Customer Company</label>
                    <input
                      id="reg-company"
                      type="text"
                      className="form-control"
                      placeholder="e.g. Horizon Logistics Pvt Ltd"
                      value={dealForm.customer_company}
                      onChange={(e) => setDealForm({ ...dealForm, customer_company: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label" htmlFor="reg-email">Customer Email</label>
                    <input
                      id="reg-email"
                      type="email"
                      className="form-control"
                      placeholder="priya@horizon.com"
                      value={dealForm.customer_email}
                      onChange={(e) => setDealForm({ ...dealForm, customer_email: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="reg-phone">Customer Phone</label>
                    <input
                      id="reg-phone"
                      type="tel"
                      className="form-control"
                      placeholder="+91 9876543210"
                      value={dealForm.customer_phone}
                      onChange={(e) => setDealForm({ ...dealForm, customer_phone: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label form-label-required" htmlFor="reg-value">Expected Deal Value (₹)</label>
                    <input
                      id="reg-value"
                      type="number"
                      min="0"
                      step="0.01"
                      className="form-control"
                      placeholder="e.g. 250000"
                      value={dealForm.expected_value}
                      onChange={(e) => setDealForm({ ...dealForm, expected_value: e.target.value })}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="reg-territory">Territory</label>
                    <input
                      id="reg-territory"
                      type="text"
                      className="form-control"
                      placeholder="e.g. India West"
                      value={dealForm.territory}
                      onChange={(e) => setDealForm({ ...dealForm, territory: e.target.value })}
                    />
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="reg-close-date">Expected Close Date</label>
                  <input
                    id="reg-close-date"
                    type="date"
                    className="form-control"
                    value={dealForm.expected_close_date}
                    onChange={(e) => setDealForm({ ...dealForm, expected_close_date: e.target.value })}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="reg-evidence">Engagement Evidence / Qualification Summary</label>
                  <textarea
                    id="reg-evidence"
                    rows={3}
                    className="form-control"
                    placeholder="Meeting date, RFP reference, customer problem statement..."
                    value={dealForm.evidence}
                    onChange={(e) => setDealForm({ ...dealForm, evidence: e.target.value })}
                  />
                </div>
              </div>

              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setDealModalOpen(false)} disabled={submittingDeal}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={submittingDeal}>
                  {submittingDeal ? 'Submitting...' : 'Submit Deal Registration'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default PartnerPortal;
