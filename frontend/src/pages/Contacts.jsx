import React, { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { contactApi } from '../api/contactApi';
import { leadApi } from '../api/leadApi';
import { formatDate } from '../utils/formatters';
import { extractErrorMessage } from '../utils/validation';
import { useToast } from '../context/ToastContext';
import { useDialogA11y } from '../hooks/useDialogA11y';
import { SkeletonTable } from '../components/Skeleton';
import { EmptyState } from '../components/EmptyState';
import { SearchBar } from '../components/SearchBar';
import { Pagination } from '../components/Pagination';
import { ConfirmModal } from '../components/ConfirmModal';
import {
  Contact,
  Phone,
  Mail,
  Building2,
  Plus,
  Edit,
  Trash2,
  ArrowRightCircle,
  Filter,
  Layers,
  UserCheck,
  Clock,
  X,
  FileText,
  Bot,
} from 'lucide-react';

const EMPTY_FORM = {
  name: '',
  phone: '',
  email: '',
  company_name: '',
  source: '',
  lead_info: '',
};

export const Contacts = () => {
  const { showToast } = useToast();
  const [contacts, setContacts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [conversionFilter, setConversionFilter] = useState(''); // '' (all) | 'unconverted' | 'converted' | 'website_inbox'
  const [sourceFilter, setSourceFilter] = useState('');
  const [sources, setSources] = useState([]);
  const [currentPage, setCurrentPage] = useState(1);
  const [totalCount, setTotalCount] = useState(0);
  const [loadError, setLoadError] = useState(null);
  const [metrics, setMetrics] = useState({ total: 0, unconverted: 0, converted: 0 });
  const pageSize = 20;

  // Create/Edit Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [editingContact, setEditingContact] = useState(null);
  const [formData, setFormData] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);

  // Convert to Lead Modal state
  const [convertTarget, setConvertTarget] = useState(null);
  const [convertPriority, setConvertPriority] = useState('MEDIUM');
  const [convertValue, setConvertValue] = useState('');
  const [converting, setConverting] = useState(false);

  // Delete Confirm state
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const formDialogRef = useDialogA11y(modalOpen, () => {
    if (!saving) setModalOpen(false);
  });
  const convertDialogRef = useDialogA11y(Boolean(convertTarget), () => {
    if (!converting) setConvertTarget(null);
  });

  useEffect(() => {
    leadApi
      .getSources()
      .then((res) => {
        const list = res.results || (Array.isArray(res) ? res : []);
        setSources(list);
      })
      .catch(() => {});
  }, []);

  const fetchContacts = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const params = { page: currentPage, page_size: pageSize };
      if (search.trim()) params.search = search.trim();
      if (conversionFilter === 'unconverted') params.converted = 'false';
      if (conversionFilter === 'converted') params.converted = 'true';
      if (conversionFilter === 'website_inbox') params.website_inbox = '1';
      if (sourceFilter) params.source_id = sourceFilter;

      const metricParams = { page_size: 100 };
      if (search.trim()) metricParams.search = search.trim();
      if (sourceFilter) metricParams.source_id = sourceFilter;

      const [res, snapRes] = await Promise.all([
        contactApi.getContacts(params),
        contactApi.getContacts(metricParams),
      ]);

      const data = res.results || res.data || (Array.isArray(res) ? res : []);
      setContacts(data);
      setTotalCount(res.count ?? (Array.isArray(res) ? res.length : 0));

      const snapRows = snapRes.results || snapRes.data || (Array.isArray(snapRes) ? snapRes : []);
      const convertedCount = snapRows.filter((c) => c.is_converted || c.lead).length;
      const totalSnapshot = snapRes.count ?? snapRows.length;
      setMetrics({
        total: totalSnapshot,
        unconverted: Math.max(0, totalSnapshot - convertedCount),
        converted: convertedCount,
      });
    } catch (err) {
      const msg = extractErrorMessage(err, 'Failed to fetch contacts');
      setLoadError(msg);
      showToast(msg, 'error');
    } finally {
      setLoading(false);
    }
  }, [search, conversionFilter, sourceFilter, currentPage, showToast]);

  useEffect(() => {
    fetchContacts();
  }, [fetchContacts]);

  const handleOpenCreate = () => {
    setEditingContact(null);
    setFormData(EMPTY_FORM);
    setModalOpen(true);
  };

  const handleOpenEdit = (contact) => {
    setEditingContact(contact);
    setFormData({
      name: contact.name || '',
      phone: contact.phone || '',
      email: contact.email || '',
      company_name: contact.company_name || '',
      source: contact.source || '',
      lead_info: contact.lead_info || '',
    });
    setModalOpen(true);
  };

  const handleSaveContact = async (e) => {
    e.preventDefault();
    if (!formData.name.trim()) {
      showToast('Contact name is required.', 'error');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        name: formData.name.trim(),
        phone: formData.phone.trim(),
        email: formData.email.trim() || null,
        company_name: formData.company_name.trim(),
        source: formData.source ? Number(formData.source) : null,
        lead_info: formData.lead_info.trim(),
      };
      if (editingContact) {
        await contactApi.updateContact(editingContact.id, payload);
        showToast('Contact updated successfully.', 'success');
      } else {
        await contactApi.createContact(payload);
        showToast('Contact created successfully.', 'success');
      }
      setModalOpen(false);
      fetchContacts();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to save contact'), 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleConfirmConvert = async (e) => {
    e.preventDefault();
    if (!convertTarget) return;
    setConverting(true);
    try {
      const res = await contactApi.convertToLead(convertTarget.id, {
        priority: convertPriority,
        expected_value: convertValue ? Number(convertValue) : 0,
      });
      showToast(res.message || 'Contact converted to Lead!', 'success');
      setConvertTarget(null);
      setConvertPriority('MEDIUM');
      setConvertValue('');
      fetchContacts();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to convert contact to lead'), 'error');
    } finally {
      setConverting(false);
    }
  };

  const handleDeleteContact = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await contactApi.deleteContact(deleteTarget.id);
      showToast(`Contact '${deleteTarget.name}' deleted.`, 'success');
      setDeleteTarget(null);
      fetchContacts();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to delete contact'), 'error');
    } finally {
      setDeleting(false);
    }
  };

  const handleFilterShortcut = (val) => {
    setConversionFilter(val);
    setCurrentPage(1);
  };

  const hasActiveFilters = Boolean(search || sourceFilter || conversionFilter !== '');

  return (
    <div className="contacts-page">
      <div className="page-header">
        <div>
          <h1 className="page-title">
            <Contact size={26} />
            <span>Contacts</span>
          </h1>
          <p className="page-subtitle">
            Manage contacts and prospective lead information before turning them into active CRM Leads
          </p>
        </div>

        <div className="page-actions">
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleOpenCreate}
            style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}
          >
            <Plus size={16} />
            <span>Add Contact</span>
          </button>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="leads-summary-grid cols-3" style={{ marginBottom: '1.25rem' }}>
        <div
          className={`lead-summary-card summary-card-accent-amber ${conversionFilter === 'unconverted' ? 'summary-card-active' : ''}`}
          style={{ cursor: 'pointer' }}
          role="button"
          tabIndex={0}
          onClick={() => handleFilterShortcut('unconverted')}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              handleFilterShortcut('unconverted');
            }
          }}
        >
          <div className="summary-card-header">
            <span className="summary-card-label">Not Turned into Lead</span>
            <div className="summary-card-icon-wrap" style={{ color: '#f59e0b' }}>
              <Clock size={16} />
            </div>
          </div>
          <div className="summary-card-value">{metrics.unconverted}</div>
          <div className="summary-card-sub">
            <span style={{ color: '#f59e0b', fontWeight: 600 }}>Pre-Lead Contacts</span>
            <span>• Pending qualification</span>
          </div>
        </div>

        <div
          className={`lead-summary-card summary-card-accent-blue ${conversionFilter === '' ? 'summary-card-active' : ''}`}
          style={{ cursor: 'pointer' }}
          role="button"
          tabIndex={0}
          onClick={() => handleFilterShortcut('')}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              handleFilterShortcut('');
            }
          }}
        >
          <div className="summary-card-header">
            <span className="summary-card-label">All Contacts</span>
            <div className="summary-card-icon-wrap" style={{ color: 'var(--info, #0284c7)' }}>
              <Layers size={16} />
            </div>
          </div>
          <div className="summary-card-value">{metrics.total}</div>
          <div className="summary-card-sub">
            <span style={{ color: 'var(--info, #0284c7)', fontWeight: 600 }}>Total Directory</span>
            <span>• All recorded contacts</span>
          </div>
        </div>

        <div
          className={`lead-summary-card summary-card-accent-emerald ${conversionFilter === 'converted' ? 'summary-card-active' : ''}`}
          style={{ cursor: 'pointer' }}
          role="button"
          tabIndex={0}
          onClick={() => handleFilterShortcut('converted')}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              handleFilterShortcut('converted');
            }
          }}
        >
          <div className="summary-card-header">
            <span className="summary-card-label">Converted to Leads</span>
            <div className="summary-card-icon-wrap" style={{ color: 'var(--success, #10b981)' }}>
              <UserCheck size={16} />
            </div>
          </div>
          <div className="summary-card-value">{metrics.converted}</div>
          <div className="summary-card-sub">
            <span style={{ color: 'var(--success, #10b981)', fontWeight: 600 }}>Active in Pipeline</span>
            <span>• Linked to leads</span>
          </div>
        </div>
      </div>

      {/* Filters Bar */}
      <div className="filter-bar" style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem', alignItems: 'center' }}>
        <div style={{ flex: '1 1 260px', minWidth: '220px' }}>
          <SearchBar
            value={search}
            onChange={(val) => {
              setSearch(val);
              setCurrentPage(1);
            }}
            placeholder="Search by name, phone, email, or lead info..."
          />
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
          <Filter size={15} className="text-dim" />
          <select
            className="form-select"
            value={conversionFilter}
            onChange={(e) => {
              setConversionFilter(e.target.value);
              setCurrentPage(1);
            }}
            style={{ width: 'auto', minWidth: '175px' }}
          >
            <option value="">All Contacts</option>
            <option value="unconverted">Not Turned into Lead</option>
            <option value="converted">Converted to Lead</option>
            <option value="website_inbox">Website Inbox</option>
          </select>

          {conversionFilter === 'website_inbox' && (
            <a
              href="https://entaura.ai/dashboard"
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-secondary btn-sm"
            >
              Open website dashboard
            </a>
          )}

          {sources.length > 0 && (
            <select
              className="form-select"
              value={sourceFilter}
              onChange={(e) => {
                setSourceFilter(e.target.value);
                setCurrentPage(1);
              }}
              style={{ width: 'auto', minWidth: '140px' }}
            >
              <option value="">All Sources</option>
              {sources.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          )}

          {hasActiveFilters && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                setSearch('');
                setSourceFilter('');
                setConversionFilter('');
                setCurrentPage(1);
              }}
              style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}
            >
              <X size={14} />
              <span>Reset</span>
            </button>
          )}
        </div>
      </div>

      {/* Contacts Table */}
      <div className="table-responsive">
        {loading ? (
          <SkeletonTable rows={6} cols={6} />
        ) : loadError ? (
          <EmptyState
            title="Could not load contacts"
            message={loadError}
            actionLabel="Retry"
            onAction={fetchContacts}
          />
        ) : contacts.length === 0 ? (
          <EmptyState
            title="No contacts found"
            message={
              conversionFilter === 'unconverted'
                ? 'No unconverted contacts yet. Add a contact to track prospect details before turning them into a Lead.'
                : 'No contacts match your current filters.'
            }
            actionLabel="Add Contact"
            onAction={handleOpenCreate}
          />
        ) : (
          <table className="crm-table">
            <thead>
              <tr>
                <th>Contact Name</th>
                <th>Phone Number</th>
                <th>Email</th>
                <th>Lead Info & Status</th>
                <th>Source / Added</th>
                <th style={{ textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {contacts.map((contact) => (
                <tr key={contact.id}>
                  <td>
                    <div className="lead-name-cell">
                      <span className="lead-primary-name">{contact.name}</span>
                      {contact.company_name && (
                        <span className="text-dim font-xs" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.25rem' }}>
                          <Building2 size={12} /> {contact.company_name}
                        </span>
                      )}
                    </div>
                  </td>

                  <td>
                    {contact.phone ? (
                      <a href={`tel:${contact.phone}`} className="contact-item" style={{ color: 'inherit', textDecoration: 'none' }}>
                        <Phone size={13} className="text-dim" /> {contact.phone}
                      </a>
                    ) : (
                      <span className="text-dim">—</span>
                    )}
                  </td>

                  <td className="table-truncate-cell">
                    {contact.email ? (
                      <a href={`mailto:${contact.email}`} className="contact-item" style={{ color: 'inherit', textDecoration: 'none' }}>
                        <Mail size={13} className="text-dim" /> {contact.email}
                      </a>
                    ) : (
                      <span className="text-dim">—</span>
                    )}
                  </td>

                  <td style={{ maxWidth: '300px' }}>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.3rem' }}>
                      <div>
                        {contact.is_converted && contact.lead ? (
                          <Link
                            to={`/leads/${contact.lead}`}
                            className="badge badge-success"
                            style={{ textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}
                          >
                            <UserCheck size={12} />
                            <span>Lead #{contact.lead}{contact.lead_stage_name ? ` • ${contact.lead_stage_name}` : ''}</span>
                          </Link>
                        ) : (
                          <span className="badge badge-warning" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                            <Clock size={12} />
                            <span>Not Turned into Lead</span>
                          </span>
                        )}
                        {contact.website_profile_summary && (
                          <span
                            className="badge badge-primary"
                            style={{ marginLeft: '0.35rem' }}
                            title={`Products: ${(contact.website_profile_summary.products_interest || []).join(', ') || 'none'}`}
                          >
                            entaura.ai · {contact.website_profile_summary.first_capture_method || 'web'} · {contact.website_profile_summary.classification}
                          </span>
                        )}
                      </div>
                      {contact.website_profile_summary?.first_message && (
                        <span className="font-xs text-dim" style={{ fontStyle: 'italic' }}>
                          "{contact.website_profile_summary.first_message}"
                        </span>
                      )}
                      {contact.lead_info ? (
                        <span
                          className="font-xs text-dim"
                          style={{
                            display: '-webkit-box',
                            WebkitLineClamp: 2,
                            WebkitBoxOrient: 'vertical',
                            overflow: 'hidden',
                            lineHeight: 1.4,
                          }}
                          title={contact.lead_info}
                        >
                          <FileText size={11} style={{ display: 'inline', marginRight: '0.25rem', verticalAlign: 'middle' }} />
                          {contact.lead_info}
                        </span>
                      ) : (
                        <span className="font-xs text-dim">No lead info added</span>
                      )}
                    </div>
                  </td>

                  <td>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.15rem' }}>
                      <span className="font-xs" style={{ fontWeight: 500 }}>
                        {contact.source_name || 'Direct'}
                      </span>
                      <span className="font-xs text-dim">{formatDate(contact.created_at)}</span>
                    </div>
                  </td>

                  <td style={{ textAlign: 'right' }}>
                    <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem', justifyContent: 'flex-end' }}>
                      {!contact.is_converted && (
                        <button
                          type="button"
                          className="btn btn-primary btn-xs"
                          onClick={() => {
                            setConvertTarget(contact);
                            setConvertPriority('MEDIUM');
                            setConvertValue('');
                          }}
                          style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}
                          title="Turn this contact into a Lead"
                        >
                          <ArrowRightCircle size={13} />
                          <span>Turn into Lead</span>
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-secondary btn-xs"
                        onClick={() => handleOpenEdit(contact)}
                        title="Edit contact"
                      >
                        <Edit size={13} />
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-xs"
                        style={{ color: 'var(--danger)' }}
                        onClick={() => setDeleteTarget(contact)}
                        title="Delete contact"
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {totalCount > pageSize && (
        <div style={{ marginTop: '1rem' }}>
          <Pagination
            currentPage={currentPage}
            totalCount={totalCount}
            pageSize={pageSize}
            onPageChange={setCurrentPage}
          />
        </div>
      )}

      {/* Create / Edit Contact Modal */}
      {modalOpen && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget && !saving) setModalOpen(false);
          }}
        >
          <div className="modal-container modal-container-md" role="dialog" aria-modal="true" ref={formDialogRef}>
            <div className="modal-header">
              <div className="modal-title-row">
                <Contact size={18} color="var(--primary)" />
                <h3>{editingContact ? 'Edit Contact' : 'Add New Contact'}</h3>
              </div>
              <button type="button" className="modal-close-btn" onClick={() => !saving && setModalOpen(false)} aria-label="Close">
                <X size={18} />
              </button>
            </div>
            <form onSubmit={handleSaveContact}>
              <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
                <div className="form-group">
                  <label className="form-label">Full Name *</label>
                  <input
                    type="text"
                    className="form-input"
                    value={formData.name}
                    onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                    placeholder="e.g. Aarav Sharma"
                    required
                  />
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                  <div className="form-group">
                    <label className="form-label">Phone Number</label>
                    <input
                      type="text"
                      className="form-input"
                      value={formData.phone}
                      onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
                      placeholder="+91 98765 43210"
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Email Address</label>
                    <input
                      type="email"
                      className="form-input"
                      value={formData.email}
                      onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                      placeholder="name@company.com"
                    />
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                  <div className="form-group">
                    <label className="form-label">Company</label>
                    <input
                      type="text"
                      className="form-input"
                      value={formData.company_name}
                      onChange={(e) => setFormData({ ...formData, company_name: e.target.value })}
                      placeholder="Organization name"
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Source</label>
                    <select
                      className="form-select"
                      value={formData.source}
                      onChange={(e) => setFormData({ ...formData, source: e.target.value })}
                    >
                      <option value="">Select source...</option>
                      {sources.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label">Lead Info / Notes</label>
                  <textarea
                    className="form-textarea"
                    rows={3}
                    value={formData.lead_info}
                    onChange={(e) => setFormData({ ...formData, lead_info: e.target.value })}
                    placeholder="Capture inquiry details, interest, or context before turning into a Lead..."
                  />
                </div>
              </div>

              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setModalOpen(false)} disabled={saving}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? 'Saving...' : editingContact ? 'Save Changes' : 'Create Contact'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Convert to Lead Modal */}
      {convertTarget && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget && !converting) setConvertTarget(null);
          }}
        >
          <div className="modal-container modal-container-sm" role="dialog" aria-modal="true" ref={convertDialogRef}>
            <div className="modal-header">
              <div className="modal-title-row">
                <ArrowRightCircle size={18} color="var(--primary)" />
                <h3>Turn Contact into Lead</h3>
              </div>
              <button type="button" className="modal-close-btn" onClick={() => !converting && setConvertTarget(null)} aria-label="Close">
                <X size={18} />
              </button>
            </div>
            <form onSubmit={handleConfirmConvert}>
              <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
                <p className="font-sm text-dim" style={{ margin: 0 }}>
                  Create an active CRM Lead for <strong>{convertTarget.name}</strong>
                  {convertTarget.company_name ? ` (${convertTarget.company_name})` : ''} using their saved phone, email, and lead info.
                </p>

                <div className="form-group">
                  <label className="form-label">Initial Priority</label>
                  <select
                    className="form-select"
                    value={convertPriority}
                    onChange={(e) => setConvertPriority(e.target.value)}
                  >
                    <option value="LOW">Low</option>
                    <option value="MEDIUM">Medium</option>
                    <option value="HIGH">High</option>
                    <option value="URGENT">Urgent</option>
                  </select>
                </div>

                <div className="form-group">
                  <label className="form-label">Expected Deal Value</label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    className="form-input"
                    value={convertValue}
                    onChange={(e) => setConvertValue(e.target.value)}
                    placeholder="0.00"
                  />
                </div>
              </div>
              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setConvertTarget(null)} disabled={converting}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={converting}>
                  {converting ? 'Converting...' : 'Convert to Lead'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Delete Confirm Modal */}
      <ConfirmModal
        isOpen={Boolean(deleteTarget)}
        title="Delete Contact"
        message={`Are you sure you want to delete contact "${deleteTarget?.name || ''}"?`}
        confirmLabel={deleting ? 'Deleting...' : 'Delete'}
        variant="danger"
        onConfirm={handleDeleteContact}
        onCancel={() => !deleting && setDeleteTarget(null)}
      />
    </div>
  );
};
