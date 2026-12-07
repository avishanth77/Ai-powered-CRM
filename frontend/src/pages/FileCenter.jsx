import React, { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { fileApi } from '../api/fileApi';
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
  FolderOpen,
  Upload,
  Download,
  Eye,
  Trash2,
  Edit,
  FileText,
  Image as ImageIcon,
  FileSpreadsheet,
  File,
  Filter,
  Layers,
  Briefcase,
  X,
  Building2,
} from 'lucide-react';

const CATEGORY_OPTIONS = [
  { value: 'PROPOSAL', label: 'Proposal' },
  { value: 'IMAGE', label: 'Image' },
  { value: 'CONTRACT', label: 'Contract' },
  { value: 'QUOTATION', label: 'Quotation' },
  { value: 'BROCHURE', label: 'Brochure' },
  { value: 'DOCUMENT', label: 'Document' },
  { value: 'OTHER', label: 'Other' },
];

const FILE_TYPE_OPTIONS = [
  { value: 'image', label: 'Images' },
  { value: 'pdf', label: 'PDFs' },
  { value: 'document', label: 'Documents' },
  { value: 'spreadsheet', label: 'Spreadsheets' },
  { value: 'other', label: 'Other' },
];

const formatFileSize = (bytes) => {
  if (!bytes || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx += 1;
  }
  return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
};

const renderFileIcon = (typeGroup) => {
  if (typeGroup === 'image') return <ImageIcon size={18} color="#10b981" />;
  if (typeGroup === 'pdf') return <FileText size={18} color="#ef4444" />;
  if (typeGroup === 'spreadsheet') return <FileSpreadsheet size={18} color="#22c55e" />;
  if (typeGroup === 'document') return <FileText size={18} color="#3b82f6" />;
  return <File size={18} color="#8b5cf6" />;
};

const inferCategoryFromFile = (file) => {
  if (!file) return 'DOCUMENT';
  if (file.type?.startsWith('image/')) return 'IMAGE';
  const name = (file.name || '').toLowerCase();
  if (name.includes('proposal')) return 'PROPOSAL';
  if (name.includes('quote') || name.includes('quotation')) return 'QUOTATION';
  if (name.includes('contract') || name.includes('agreement')) return 'CONTRACT';
  if (name.includes('brochure')) return 'BROCHURE';
  return 'DOCUMENT';
};

export const FileCenter = () => {
  const { showToast } = useToast();
  const [files, setFiles] = useState([]);
  const [leads, setLeads] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);

  // Filters
  const [search, setSearch] = useState('');
  const [leadFilter, setLeadFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [fileTypeFilter, setFileTypeFilter] = useState('');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [currentPage, setCurrentPage] = useState(1);
  const [totalCount, setTotalCount] = useState(0);
  const [metrics, setMetrics] = useState({ total: 0, proposals: 0, images: 0, docs: 0 });
  const pageSize = 20;

  // Upload / Edit Modal state
  const [uploadOpen, setUploadOpen] = useState(false);
  const [editingFile, setEditingFile] = useState(null);
  const [selectedLead, setSelectedLead] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('PROPOSAL');
  const [fileTitle, setFileTitle] = useState('');
  const [fileNotes, setFileNotes] = useState('');
  const [pickedFile, setPickedFile] = useState(null);
  const [saving, setSaving] = useState(false);

  // Delete Confirm state
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  // Preview Modal state
  const [previewItem, setPreviewItem] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [previewText, setPreviewText] = useState(null);
  const [previewMime, setPreviewMime] = useState('');
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState('');

  const dialogRef = useDialogA11y(uploadOpen, () => {
    if (!saving) setUploadOpen(false);
  });

  const closePreview = useCallback(() => {
    setPreviewUrl((prev) => {
      if (prev) window.URL.revokeObjectURL(prev);
      return null;
    });
    setPreviewItem(null);
    setPreviewText(null);
    setPreviewMime('');
    setPreviewError('');
  }, []);

  const previewDialogRef = useDialogA11y(Boolean(previewItem), closePreview);

  useEffect(() => {
    return () => {
      if (previewUrl) window.URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  useEffect(() => {
    leadApi
      .getLeads({ page_size: 100 })
      .then((res) => {
        const list = res.results || res.data || (Array.isArray(res) ? res : []);
        setLeads(list);
      })
      .catch(() => {});
  }, []);

  const fetchFiles = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const params = { page: currentPage, page_size: pageSize };
      if (search.trim()) params.search = search.trim();
      if (leadFilter) params.lead = leadFilter;
      if (categoryFilter) params.category = categoryFilter;
      if (fileTypeFilter) params.file_type = fileTypeFilter;
      if (fromDate) params.from_date = fromDate;
      if (toDate) params.to_date = toDate;

      const metricParams = { page_size: 100 };
      if (search.trim()) metricParams.search = search.trim();
      if (leadFilter) metricParams.lead = leadFilter;

      const [res, snapRes] = await Promise.all([
        fileApi.getFiles(params),
        fileApi.getFiles(metricParams),
      ]);

      const data = res.results || res.data || (Array.isArray(res) ? res : []);
      setFiles(data);
      setTotalCount(res.count ?? (Array.isArray(res) ? res.length : 0));

      const snapRows = snapRes.results || snapRes.data || (Array.isArray(snapRes) ? snapRes : []);
      setMetrics({
        total: snapRes.count ?? snapRows.length,
        proposals: snapRows.filter((f) => f.category === 'PROPOSAL' || f.category === 'QUOTATION').length,
        images: snapRows.filter((f) => f.category === 'IMAGE' || f.file_type_group === 'image').length,
        docs: snapRows.filter((f) => ['CONTRACT', 'BROCHURE', 'DOCUMENT'].includes(f.category)).length,
      });
    } catch (err) {
      const msg = extractErrorMessage(err, 'Failed to fetch files');
      setLoadError(msg);
      showToast(msg, 'error');
    } finally {
      setLoading(false);
    }
  }, [search, leadFilter, categoryFilter, fileTypeFilter, fromDate, toDate, currentPage, showToast]);

  useEffect(() => {
    fetchFiles();
  }, [fetchFiles]);

  const handleOpenUpload = () => {
    setEditingFile(null);
    setSelectedLead(leadFilter || '');
    setSelectedCategory('PROPOSAL');
    setFileTitle('');
    setFileNotes('');
    setPickedFile(null);
    setUploadOpen(true);
  };

  const handleOpenEdit = (item) => {
    setEditingFile(item);
    setSelectedLead(String(item.lead));
    setSelectedCategory(item.category || 'DOCUMENT');
    setFileTitle(item.title || '');
    setFileNotes(item.notes || '');
    setPickedFile(null);
    setUploadOpen(true);
  };

  const handleFileChange = (e) => {
    const file = e.target.files?.[0] || null;
    setPickedFile(file);
    if (file) {
      if (!fileTitle.trim()) {
        setFileTitle(file.name);
      }
      setSelectedCategory(inferCategoryFromFile(file));
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (!editingFile && !selectedLead) {
      showToast('Please select a Lead for this file.', 'error');
      return;
    }
    if (!editingFile && !pickedFile) {
      showToast('Please choose a file to upload.', 'error');
      return;
    }

    setSaving(true);
    try {
      if (editingFile) {
        await fileApi.updateFile(editingFile.id, {
          title: fileTitle.trim() || editingFile.original_filename,
          category: selectedCategory,
          notes: fileNotes.trim(),
        });
        showToast('File details updated.', 'success');
      } else {
        const fd = new FormData();
        fd.append('lead', selectedLead);
        fd.append('category', selectedCategory);
        fd.append('title', fileTitle.trim() || pickedFile.name);
        fd.append('notes', fileNotes.trim());
        fd.append('file', pickedFile);
        await fileApi.uploadFile(fd);
        showToast('File attached to lead successfully.', 'success');
      }
      setUploadOpen(false);
      fetchFiles();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to save file'), 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleDownload = async (item) => {
    try {
      await fileApi.downloadFile(item.id, item.original_filename || item.title);
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to download file'), 'error');
    }
  };

  const handleOpenPreview = async (item) => {
    setPreviewUrl((prev) => {
      if (prev) window.URL.revokeObjectURL(prev);
      return null;
    });
    setPreviewItem(item);
    setPreviewText(null);
    setPreviewMime('');
    setPreviewError('');
    setPreviewLoading(true);
    try {
      const { blob, contentType } = await fileApi.previewFile(item.id);
      const mime = (contentType || '').split(';')[0].trim().toLowerCase();
      setPreviewMime(mime);
      if (mime.startsWith('text/')) {
        const text = await blob.text();
        setPreviewText(text);
      } else {
        const url = window.URL.createObjectURL(blob);
        setPreviewUrl(url);
      }
    } catch (err) {
      setPreviewError(
        err?.response?.status === 400
          ? 'In-browser preview is available for images, PDFs, TXT, and CSV files. Please download this file to view it.'
          : extractErrorMessage(err, 'Could not load file preview.')
      );
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await fileApi.deleteFile(deleteTarget.id);
      showToast(`Deleted '${deleteTarget.title || deleteTarget.original_filename}'.`, 'success');
      setDeleteTarget(null);
      fetchFiles();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to delete file'), 'error');
    } finally {
      setDeleting(false);
    }
  };

  const handleResetFilters = () => {
    setSearch('');
    setLeadFilter('');
    setCategoryFilter('');
    setFileTypeFilter('');
    setFromDate('');
    setToDate('');
    setCurrentPage(1);
  };

  const hasActiveFilters = Boolean(search || leadFilter || categoryFilter || fileTypeFilter || fromDate || toDate);

  return (
    <div className="file-center-page">
      <div className="page-header">
        <div>
          <h1 className="page-title">
            <FolderOpen size={26} />
            <span>File Center</span>
          </h1>
          <p className="page-subtitle">
            Attach, organize, and filter proposals, images, contracts, and documents linked to each Lead
          </p>
        </div>

        <div className="page-actions">
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleOpenUpload}
            style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}
          >
            <Upload size={16} />
            <span>Attach File</span>
          </button>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="leads-summary-grid cols-4" style={{ marginBottom: '1.25rem' }}>
        <div
          className={`lead-summary-card summary-card-accent-blue ${!categoryFilter && !fileTypeFilter ? 'summary-card-active' : ''}`}
          style={{ cursor: 'pointer' }}
          onClick={() => {
            setCategoryFilter('');
            setFileTypeFilter('');
            setCurrentPage(1);
          }}
        >
          <div className="summary-card-header">
            <span className="summary-card-label">All Files</span>
            <div className="summary-card-icon-wrap" style={{ color: 'var(--info, #0284c7)' }}>
              <Layers size={16} />
            </div>
          </div>
          <div className="summary-card-value">{metrics.total}</div>
          <div className="summary-card-sub">
            <span style={{ color: 'var(--info, #0284c7)', fontWeight: 600 }}>Total Repository</span>
          </div>
        </div>

        <div
          className={`lead-summary-card summary-card-accent-purple ${categoryFilter === 'PROPOSAL' ? 'summary-card-active' : ''}`}
          style={{ cursor: 'pointer' }}
          onClick={() => {
            setCategoryFilter((prev) => (prev === 'PROPOSAL' ? '' : 'PROPOSAL'));
            setFileTypeFilter('');
            setCurrentPage(1);
          }}
        >
          <div className="summary-card-header">
            <span className="summary-card-label">Proposals & Quotes</span>
            <div className="summary-card-icon-wrap" style={{ color: '#8b5cf6' }}>
              <Briefcase size={16} />
            </div>
          </div>
          <div className="summary-card-value">{metrics.proposals}</div>
          <div className="summary-card-sub">
            <span style={{ color: '#8b5cf6', fontWeight: 600 }}>Sales Collateral</span>
          </div>
        </div>

        <div
          className={`lead-summary-card summary-card-accent-emerald ${fileTypeFilter === 'image' ? 'summary-card-active' : ''}`}
          style={{ cursor: 'pointer' }}
          onClick={() => {
            setFileTypeFilter((prev) => (prev === 'image' ? '' : 'image'));
            setCategoryFilter('');
            setCurrentPage(1);
          }}
        >
          <div className="summary-card-header">
            <span className="summary-card-label">Images</span>
            <div className="summary-card-icon-wrap" style={{ color: '#10b981' }}>
              <ImageIcon size={16} />
            </div>
          </div>
          <div className="summary-card-value">{metrics.images}</div>
          <div className="summary-card-sub">
            <span style={{ color: '#10b981', fontWeight: 600 }}>Photos & Screenshots</span>
          </div>
        </div>

        <div
          className={`lead-summary-card summary-card-accent-amber ${categoryFilter === 'DOCUMENT' ? 'summary-card-active' : ''}`}
          style={{ cursor: 'pointer' }}
          onClick={() => {
            setCategoryFilter((prev) => (prev === 'DOCUMENT' ? '' : 'DOCUMENT'));
            setFileTypeFilter('');
            setCurrentPage(1);
          }}
        >
          <div className="summary-card-header">
            <span className="summary-card-label">Contracts & Docs</span>
            <div className="summary-card-icon-wrap" style={{ color: '#f59e0b' }}>
              <FileText size={16} />
            </div>
          </div>
          <div className="summary-card-value">{metrics.docs}</div>
          <div className="summary-card-sub">
            <span style={{ color: '#f59e0b', fontWeight: 600 }}>Agreements & Specs</span>
          </div>
        </div>
      </div>

      {/* Filters Bar */}
      <div className="filter-bar" style={{ display: 'flex', flexWrap: 'wrap', gap: '0.65rem', marginBottom: '1rem', alignItems: 'center' }}>
        <div style={{ flex: '1 1 240px', minWidth: '200px' }}>
          <SearchBar
            value={search}
            onChange={(val) => {
              setSearch(val);
              setCurrentPage(1);
            }}
            placeholder="Search by file title, filename, lead, or notes..."
          />
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
          <Filter size={15} className="text-dim" />
          <select
            className="form-select"
            value={leadFilter}
            onChange={(e) => {
              setLeadFilter(e.target.value);
              setCurrentPage(1);
            }}
            style={{ width: 'auto', minWidth: '170px' }}
          >
            <option value="">All Leads</option>
            {leads.map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}{l.company_name ? ` (${l.company_name})` : ''}
              </option>
            ))}
          </select>

          <select
            className="form-select"
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              setCurrentPage(1);
            }}
            style={{ width: 'auto', minWidth: '145px' }}
          >
            <option value="">All Categories</option>
            {CATEGORY_OPTIONS.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>

          <select
            className="form-select"
            value={fileTypeFilter}
            onChange={(e) => {
              setFileTypeFilter(e.target.value);
              setCurrentPage(1);
            }}
            style={{ width: 'auto', minWidth: '135px' }}
          >
            <option value="">All File Types</option>
            {FILE_TYPE_OPTIONS.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>

          <input
            type="date"
            className="form-input"
            value={fromDate}
            onChange={(e) => {
              setFromDate(e.target.value);
              setCurrentPage(1);
            }}
            title="From Date"
            style={{ width: 'auto' }}
          />
          <input
            type="date"
            className="form-input"
            value={toDate}
            onChange={(e) => {
              setToDate(e.target.value);
              setCurrentPage(1);
            }}
            title="To Date"
            style={{ width: 'auto' }}
          />

          {hasActiveFilters && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleResetFilters}
              style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}
            >
              <X size={14} />
              <span>Reset</span>
            </button>
          )}
        </div>
      </div>

      {/* Files Table */}
      <div className="table-responsive">
        {loading ? (
          <SkeletonTable rows={6} cols={6} />
        ) : loadError ? (
          <EmptyState
            title="Could not load files"
            message={loadError}
            actionLabel="Retry"
            onAction={fetchFiles}
          />
        ) : files.length === 0 ? (
          <EmptyState
            title="No files found"
            message={
              hasActiveFilters
                ? 'No attached files match your current filters.'
                : 'Attach proposals, images, contracts, or documents to any Lead from here.'
            }
            actionLabel="Attach File"
            onAction={handleOpenUpload}
          />
        ) : (
          <table className="crm-table">
            <thead>
              <tr>
                <th>File</th>
                <th>Lead</th>
                <th>Category</th>
                <th>Notes</th>
                <th>Uploaded</th>
                <th style={{ textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {files.map((item) => (
                <tr key={item.id}>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                      <div style={{ flexShrink: 0 }}>{renderFileIcon(item.file_type_group)}</div>
                      <div className="lead-name-cell">
                        <span className="lead-primary-name">{item.title || item.original_filename}</span>
                        <span className="font-xs text-dim">
                          {item.original_filename} • {formatFileSize(item.file_size)}
                        </span>
                      </div>
                    </div>
                  </td>

                  <td>
                    <div className="lead-name-cell">
                      <Link
                        to={`/leads/${item.lead}`}
                        className="lead-primary-name"
                        style={{ color: 'var(--primary-light)', textDecoration: 'none' }}
                      >
                        {item.lead_name || `Lead #${item.lead}`}
                      </Link>
                      {item.lead_company && (
                        <span className="font-xs text-dim" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.25rem' }}>
                          <Building2 size={11} /> {item.lead_company}
                        </span>
                      )}
                    </div>
                  </td>

                  <td>
                    <span className="badge badge-primary">{item.category_label || item.category}</span>
                  </td>

                  <td style={{ maxWidth: '240px' }}>
                    <span
                      className="font-xs text-dim"
                      style={{
                        display: '-webkit-box',
                        WebkitLineClamp: 2,
                        WebkitBoxOrient: 'vertical',
                        overflow: 'hidden',
                      }}
                      title={item.notes}
                    >
                      {item.notes || '—'}
                    </span>
                  </td>

                  <td>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.15rem' }}>
                      <span className="font-xs" style={{ fontWeight: 500 }}>
                        {item.uploaded_by_name || 'User'}
                      </span>
                      <span className="font-xs text-dim">{formatDate(item.created_at)}</span>
                    </div>
                  </td>

                  <td style={{ textAlign: 'right' }}>
                    <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem', justifyContent: 'flex-end' }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-xs"
                        onClick={() => handleOpenPreview(item)}
                        style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}
                        title="View file without downloading"
                      >
                        <Eye size={13} />
                        <span>View</span>
                      </button>
                      <button
                        type="button"
                        className="btn btn-primary btn-xs"
                        onClick={() => handleDownload(item)}
                        style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}
                        title="Download file"
                      >
                        <Download size={13} />
                        <span>Download</span>
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-xs"
                        onClick={() => handleOpenEdit(item)}
                        title="Edit file details"
                      >
                        <Edit size={13} />
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-xs"
                        style={{ color: 'var(--danger)' }}
                        onClick={() => setDeleteTarget(item)}
                        title="Delete file"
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

      {/* Upload / Edit File Modal */}
      {uploadOpen && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget && !saving) setUploadOpen(false);
          }}
        >
          <div className="modal-container modal-container-md" role="dialog" aria-modal="true" ref={dialogRef}>
            <div className="modal-header">
              <div className="modal-title-row">
                <FolderOpen size={18} color="var(--primary)" />
                <h3>{editingFile ? 'Edit File Details' : 'Attach File to Lead'}</h3>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => !saving && setUploadOpen(false)}
                aria-label="Close"
              >
                <X size={18} />
              </button>
            </div>
            <form onSubmit={handleSave}>
              <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
                {!editingFile && (
                  <>
                    <div className="form-group">
                      <label className="form-label form-label-required">Select Lead</label>
                      <select
                        className="form-select"
                        value={selectedLead}
                        onChange={(e) => setSelectedLead(e.target.value)}
                        required
                      >
                        <option value="">Choose a lead...</option>
                        {leads.map((l) => (
                          <option key={l.id} value={l.id}>
                            {l.name}{l.company_name ? ` (${l.company_name})` : ''}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="form-group">
                      <label className="form-label form-label-required">Choose File (Proposal, Image, PDF, Doc, etc.)</label>
                      <input
                        type="file"
                        className="form-input"
                        onChange={handleFileChange}
                        required
                      />
                      <span className="font-xs text-dim">Maximum file size: 25 MB</span>
                    </div>
                  </>
                )}

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label">Title</label>
                    <input
                      type="text"
                      className="form-input"
                      value={fileTitle}
                      onChange={(e) => setFileTitle(e.target.value)}
                      placeholder="e.g. Q4 Enterprise Proposal"
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Category</label>
                    <select
                      className="form-select"
                      value={selectedCategory}
                      onChange={(e) => setSelectedCategory(e.target.value)}
                    >
                      {CATEGORY_OPTIONS.map((c) => (
                        <option key={c.value} value={c.value}>
                          {c.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label">Notes</label>
                  <textarea
                    className="form-textarea"
                    rows={3}
                    value={fileNotes}
                    onChange={(e) => setFileNotes(e.target.value)}
                    placeholder="Optional notes about this proposal, image, or document..."
                  />
                </div>
              </div>

              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setUploadOpen(false)} disabled={saving}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? 'Uploading...' : editingFile ? 'Save Changes' : 'Attach File'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Preview File Modal */}
      {previewItem && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) closePreview();
          }}
        >
          <div className="modal-container modal-container-lg" role="dialog" aria-modal="true" ref={previewDialogRef}>
            <div className="modal-header">
              <div className="modal-title-row">
                {renderFileIcon(previewItem.file_type_group)}
                <h3>{previewItem.title || previewItem.original_filename}</h3>
              </div>
              <button type="button" className="modal-close-btn" onClick={closePreview} aria-label="Close">
                <X size={18} />
              </button>
            </div>
            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                <span className="font-xs text-dim">
                  {previewItem.original_filename} • {formatFileSize(previewItem.file_size)}
                </span>
                <span className="badge badge-primary">{previewItem.category_label || previewItem.category}</span>
              </div>

              {previewLoading ? (
                <div style={{ padding: '3rem', textAlign: 'center' }} className="text-dim">
                  Loading preview...
                </div>
              ) : previewError ? (
                <div style={{ padding: '2.5rem 1.5rem', textAlign: 'center', background: 'var(--bg-surface-elevated)', borderRadius: 'var(--radius-md)' }}>
                  <p className="font-sm text-dim" style={{ marginBottom: '1rem' }}>{previewError}</p>
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => handleDownload(previewItem)}>
                    <Download size={14} /> Download File
                  </button>
                </div>
              ) : previewMime.startsWith('image/') && previewUrl ? (
                <div style={{ textAlign: 'center', background: 'var(--bg-surface-elevated)', borderRadius: 'var(--radius-md)', padding: '0.75rem' }}>
                  <img
                    src={previewUrl}
                    alt={previewItem.title || previewItem.original_filename}
                    style={{ maxWidth: '100%', maxHeight: '65vh', objectFit: 'contain', borderRadius: 'var(--radius-sm)' }}
                  />
                </div>
              ) : previewMime === 'application/pdf' && previewUrl ? (
                <iframe
                  src={previewUrl}
                  title={previewItem.title || previewItem.original_filename}
                  style={{ width: '100%', height: '68vh', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-md)' }}
                />
              ) : previewText !== null ? (
                <pre
                  style={{
                    maxHeight: '65vh',
                    overflow: 'auto',
                    padding: '1rem',
                    margin: 0,
                    background: 'var(--bg-surface-elevated)',
                    border: '1px solid var(--border-subtle)',
                    borderRadius: 'var(--radius-md)',
                    fontSize: '0.825rem',
                    whiteSpace: 'pre-wrap',
                    wordBreak: 'break-word',
                  }}
                >
                  {previewText}
                </pre>
              ) : null}
            </div>
            <div className="modal-footer">
              <button type="button" className="btn btn-secondary" onClick={closePreview}>
                Close
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => handleDownload(previewItem)}
                style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}
              >
                <Download size={14} />
                <span>Download</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Delete Confirm Modal */}
      <ConfirmModal
        isOpen={Boolean(deleteTarget)}
        title="Delete File"
        message={`Are you sure you want to delete "${deleteTarget?.title || deleteTarget?.original_filename || ''}"?`}
        confirmLabel={deleting ? 'Deleting...' : 'Delete'}
        variant="danger"
        onConfirm={handleDelete}
        onCancel={() => !deleting && setDeleteTarget(null)}
      />
    </div>
  );
};
