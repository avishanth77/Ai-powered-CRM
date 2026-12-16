import React, { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { leadApi } from '../api/leadApi';
import { userApi } from '../api/userApi';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { extractErrorMessage, normalizeServerErrors, isValidEmail, isValidPhone } from '../utils/validation';
import { FieldError } from '../components/FieldError';
import { LEAD_PRIORITY } from '../utils/constants';
import { formatCurrency } from '../utils/formatters';
import { PriorityBadge } from '../components/PriorityBadge';
import ProductSelector from '../components/ProductSelector';
import {
  ArrowLeft,
  Save,
  UserPlus,
  Package,
  User,
  Building2,
  Target,
  DollarSign,
  Loader2,
  CheckCircle2,
  UserCheck,
  Sparkles,
} from 'lucide-react';

export const LeadCreate = () => {
  const navigate = useNavigate();
  const { user, canAssignLeads } = useAuth();
  const { showToast } = useToast();
  const [processingStep, setProcessingStep] = useState(0);

  const [formData, setFormData] = useState({
    name: '',
    first_name: '',
    last_name: '',
    phone: '',
    mobile_phone: '',
    email: '',
    job_title: '',
    department: '',
    linkedin_url: '',
    buying_role: '',
    company_name: '',
    website: '',
    industry: '',
    company_size: '',
    annual_revenue: '',
    country: '',
    state: '',
    city: '',
    address: '',
    lead_score: '0',
    buying_intent: 'MEDIUM',
    estimated_budget: '',
    purchasing_timeline: '',
    decision_maker: '',
    customer_requirements: '',
    competitor_info: '',
    qualification_notes: '',
    lead_type: 'INBOUND',
    expected_close_date: '',
    source: '',
    pipeline: '',
    stage: '',
    priority: LEAD_PRIORITY.MEDIUM,
    assigned_to: user?.id || '',
    expected_value: '0.00',
    product_ids: [],
    product_items: [],
    lost_reason: '',
    win_probability_override: '',
    win_probability_reason: '',
  });

  const [pipelines, setPipelines] = useState([]);
  const [pipelineManuallyChosen, setPipelineManuallyChosen] = useState(false);
  const [stages, setStages] = useState([]);
  const [sources, setSources] = useState([]);
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(false);
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState(null);

  const loadStagesForPipeline = (pipelineId) => {
    const params = pipelineId ? { pipeline: pipelineId } : {};
    leadApi
      .getStages(params)
      .then((res) => {
        const stageList = res.results || (Array.isArray(res) ? res : []);
        setStages(stageList);
        if (stageList.length > 0) {
          const defaultStage = stageList.find((s) => s.slug === 'new') || stageList[0];
          setFormData((prev) => ({
            ...prev,
            stage: stageList.some((s) => String(s.id) === String(prev.stage)) ? prev.stage : defaultStage.id,
          }));
        }
      })
      .catch(() => { });
  };

  useEffect(() => {
    leadApi
      .getPipelines()
      .then((res) => {
        const pipeList = res?.results || (Array.isArray(res) ? res : []);
        setPipelines(pipeList);
        const defPipe = pipeList.find((p) => p.is_default) || pipeList[0];
        if (defPipe) {
          setFormData((prev) => ({ ...prev, pipeline: prev.pipeline || defPipe.id }));
          loadStagesForPipeline(defPipe.id);
        } else {
          loadStagesForPipeline(null);
        }
      })
      .catch(() => loadStagesForPipeline(null));

    leadApi
      .getSources()
      .then((res) => setSources(res.results || (Array.isArray(res) ? res : [])))
      .catch(() => { });

    if (canAssignLeads) {
      userApi
        .getUsers()
        .then((res) => setUsers(res.results || (Array.isArray(res) ? res : [])))
        .catch(() => { });
    }
  }, [canAssignLeads]);

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => {
      const updated = { ...prev, [name]: value };
      if (name === 'first_name' || name === 'last_name') {
        const first = name === 'first_name' ? value : prev.first_name;
        const last = name === 'last_name' ? value : prev.last_name;
        if (first || last) {
          updated.name = `${first} ${last}`.trim();
        }
      }
      return updated;
    });

    if (errors[name]) {
      setErrors((prev) => ({ ...prev, [name]: null }));
    }

    if (name === 'email' || name === 'phone' || name === 'mobile_phone') {
      setErrors((prev) => {
        const next = { ...prev };
        if (next.email && next.email.includes('Please provide an Email Address or Work Phone')) {
          delete next.email;
        }
        if (next.phone && next.phone.includes('Please provide a Work Phone or Email Address')) {
          delete next.phone;
        }
        return next;
      });
    }
  };

  const handleProductPriceChange = (productId, newPrice) => {
    const parsed = newPrice === '' ? 0 : Math.max(0, parseFloat(newPrice) || 0);
    const updatedItems = (formData.product_items || []).map((item) => {
      if (item.product_id === productId) {
        return {
          ...item,
          unit_price: parsed,
          is_custom: Math.abs(parsed - (item.default_price || 0)) > 0.001,
        };
      }
      return item;
    });

    const newTotal = updatedItems.reduce(
      (sum, item) => sum + (parseFloat(item.unit_price) || 0) * (item.quantity || 1),
      0
    );

    setFormData((prev) => ({
      ...prev,
      product_items: updatedItems,
      expected_value: Number(newTotal).toFixed(2),
    }));

    if (errors.expected_value) {
      setErrors((prev) => ({ ...prev, expected_value: '' }));
    }
  };

  const handleResetProductPrice = (productId) => {
    const updatedItems = (formData.product_items || []).map((item) => {
      if (item.product_id === productId) {
        return {
          ...item,
          unit_price: item.default_price || 0,
          is_custom: false,
        };
      }
      return item;
    });

    const newTotal = updatedItems.reduce(
      (sum, item) => sum + (parseFloat(item.unit_price) || 0) * (item.quantity || 1),
      0
    );

    setFormData((prev) => ({
      ...prev,
      product_items: updatedItems,
      expected_value: Number(newTotal).toFixed(2),
    }));
  };

  const selectedStageObj = stages.find((s) => s.id === parseInt(formData.stage));
  const isLostStage = selectedStageObj && (selectedStageObj.slug === 'lost' || selectedStageObj.name.toLowerCase() === 'lost');

  const validateForm = () => {
    const newErrors = {};

    const hasEmail = Boolean(formData.email && formData.email.trim());
    const hasPhone = Boolean(formData.phone && formData.phone.trim());
    const hasMobile = Boolean(formData.mobile_phone && formData.mobile_phone.trim());

    if (!hasEmail && !hasPhone && !hasMobile) {
      newErrors.email = 'Please provide an Email Address or Work Phone.';
      newErrors.phone = 'Please provide a Work Phone or Email Address.';
    }

    if (formData.phone && !isValidPhone(formData.phone)) {
      newErrors.phone = 'Please enter a valid phone number (minimum 7 digits).';
    }
    if (formData.email && !isValidEmail(formData.email)) {
      newErrors.email = 'Please enter a valid email address.';
    }
    const expectedNum = parseFloat(formData.expected_value);
    if (Number.isNaN(expectedNum)) {
      newErrors.expected_value = 'Please enter a valid deal value.';
    } else if (expectedNum < 0) {
      newErrors.expected_value = 'Expected value cannot be negative.';
    }
    if (!formData.stage) {
      newErrors.stage = 'Please select a pipeline stage.';
    }
    if (isLostStage && !formData.lost_reason.trim()) {
      newErrors.lost_reason = 'Lost reason is mandatory when marking a lead as Lost.';
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validateForm()) {
      const hasContact = Boolean((formData.email && formData.email.trim()) || (formData.phone && formData.phone.trim()) || (formData.mobile_phone && formData.mobile_phone.trim()));
      if (!hasContact) {
        showToast('Please provide at least one contact method: Email Address or Work Phone.', 'warning');
      } else {
        showToast('Please fix the errors in the form.', 'warning');
      }
      return;
    }

    setLoading(true);
    setProcessingStep(0);
    const stepTimer1 = setTimeout(() => setProcessingStep(1), 160);
    const stepTimer2 = setTimeout(() => setProcessingStep(2), 340);

    try {
      const payload = {
        name: formData.name.trim() || `${formData.first_name} ${formData.last_name}`.trim() || 'Prospect Lead',
        first_name: formData.first_name.trim(),
        last_name: formData.last_name.trim(),
        phone: formData.phone.trim(),
        mobile_phone: formData.mobile_phone.trim(),
        email: formData.email.trim() || null,
        job_title: formData.job_title.trim(),
        department: formData.department.trim(),
        linkedin_url: formData.linkedin_url.trim() || null,
        buying_role: formData.buying_role || '',
        company_name: formData.company_name.trim() || null,
        website: formData.website.trim() || null,
        industry: formData.industry.trim(),
        company_size: formData.company_size || '',
        annual_revenue: formData.annual_revenue ? parseFloat(formData.annual_revenue) : null,
        country: formData.country.trim(),
        state: formData.state.trim(),
        city: formData.city.trim(),
        address: formData.address.trim() || null,
        lead_score: parseInt(formData.lead_score) || 0,
        buying_intent: formData.buying_intent || 'MEDIUM',
        estimated_budget: formData.estimated_budget ? parseFloat(formData.estimated_budget) : null,
        customer_requirements: formData.customer_requirements.trim(),
        purchasing_timeline: formData.purchasing_timeline || '',
        decision_maker: formData.decision_maker.trim(),
        competitor_info: formData.competitor_info.trim(),
        qualification_notes: formData.qualification_notes.trim(),
        lead_type: formData.lead_type || 'INBOUND',
        expected_close_date: formData.expected_close_date || null,
        source: formData.source ? parseInt(formData.source) : null,
        pipeline: formData.pipeline ? parseInt(formData.pipeline) : undefined,
        stage: formData.stage ? parseInt(formData.stage) : null,
        priority: formData.priority,
        assigned_to: formData.assigned_to ? parseInt(formData.assigned_to) : null,
        expected_value: parseFloat(formData.expected_value) || 0,
        product_ids: formData.product_ids || [],
        product_items: formData.product_items || [],
        lost_reason: isLostStage ? formData.lost_reason.trim() : null,
        win_probability_override: formData.win_probability_override !== '' && formData.win_probability_override !== null && formData.win_probability_override !== undefined ? parseInt(formData.win_probability_override) : null,
        win_probability_reason: (formData.win_probability_reason || '').trim(),
      };

      const res = await leadApi.createLead(payload);
      clearTimeout(stepTimer1);
      clearTimeout(stepTimer2);
      setProcessingStep(3);
      showToast(`Lead "${res.name}" successfully created!`, 'success');
      setTimeout(() => {
        navigate(`/leads/${res.id}`);
      }, 450);
    } catch (err) {
      clearTimeout(stepTimer1);
      clearTimeout(stepTimer2);
      setLoading(false);
      const msg = extractErrorMessage(err, 'Failed to create lead.');
      showToast(msg, 'error');
      if (err.response?.data?.errors) {
        const { fieldErrors, summary } = normalizeServerErrors(err.response.data.errors);
        setErrors(fieldErrors);
        setFormError(summary.length > 0 ? summary : null);
      }
    }
  };

  return (
    <div className="lead-form-page">
      {/* Top Page Header with Quick Actions */}
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '1rem', marginBottom: '1.25rem' }}>
        <div>
          <Link to="/leads" className="contact-item mb-2" style={{ marginBottom: '0.4rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
            <ArrowLeft size={15} /> Back to Leads List
          </Link>
          <h1 className="page-title" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', margin: 0 }}>
            <UserPlus size={26} color="var(--primary)" />
            <span>Create New Lead</span>
          </h1>
          <p className="page-subtitle" style={{ margin: '0.2rem 0 0 0' }}>Add a comprehensive prospect profile to your CRM pipeline</p>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <Link to="/leads" className="btn btn-secondary">
            Cancel
          </Link>
          <button
            type="submit"
            form="lead-create-form"
            className="btn btn-primary"
            disabled={loading}
            style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}
          >
            {loading ? <Loader2 size={16} className="spinner" /> : <Save size={16} />}
            <span>{loading ? 'Creating Lead...' : 'Create Lead'}</span>
          </button>
        </div>
      </div>

      <form id="lead-create-form" onSubmit={handleSubmit} className="lead-form-grid">
        {formError && (
          <div style={{ gridColumn: '1 / -1', marginBottom: '0.5rem' }}>
            <div className="toast-item toast-error" role="alert">
              <div className="toast-message">
                {formError.map((msg, i) => (
                  <div key={i}>{msg}</div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* LEFT COLUMN: Prospect Profile & Discovery */}
        <div className="lead-form-main">
          {/* Section 1: Contact Information */}
          <div className="lead-form-card">
            <div className="lead-form-card-header">
              <h3 className="lead-form-card-title">
                <User size={16} color="var(--primary)" />
                <span>Contact Information</span>
              </h3>
              <span style={{ fontSize: '0.75rem', color: 'var(--text-dim)', fontWeight: 500 }}>
                * At least one contact method required (Email or Work Phone)
              </span>
            </div>
            <div className="form-layout">

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="first-name">First Name</label>
                  <input
                    id="first-name"
                    name="first_name"
                    type="text"
                    className="form-control"
                    placeholder="e.g. John"
                    value={formData.first_name}
                    onChange={handleChange}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="last-name">Last Name</label>
                  <input
                    id="last-name"
                    name="last_name"
                    type="text"
                    className="form-control"
                    placeholder="e.g. Doe"
                    value={formData.last_name}
                    onChange={handleChange}
                  />
                </div>
              </div>

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="lead-email">
                    Email Address <span style={{ fontSize: '0.75rem', fontWeight: 500, color: 'var(--text-muted)' }}>(or Work Phone required)</span>
                  </label>
                  <input
                    id="lead-email"
                    name="email"
                    type="email"
                    className={`form-control ${errors.email ? 'border-danger' : ''}`}
                    placeholder="e.g. john.doe@company.com"
                    value={formData.email}
                    onChange={handleChange}
                    aria-invalid={Boolean(errors.email)}
                  />
                  <FieldError id="lead-email-error" message={errors.email} />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="lead-phone">
                    Work Phone <span style={{ fontSize: '0.75rem', fontWeight: 500, color: 'var(--text-muted)' }}>(or Email required)</span>
                  </label>
                  <input
                    id="lead-phone"
                    name="phone"
                    type="tel"
                    className={`form-control ${errors.phone ? 'border-danger' : ''}`}
                    placeholder="e.g. +91 9876543210"
                    value={formData.phone}
                    onChange={handleChange}
                    aria-invalid={Boolean(errors.phone)}
                  />
                  <FieldError id="lead-phone-error" message={errors.phone} />
                </div>
              </div>

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="mobile-phone">Mobile Phone</label>
                  <input
                    id="mobile-phone"
                    name="mobile_phone"
                    type="tel"
                    className="form-control"
                    placeholder="e.g. +91 9123456789"
                    value={formData.mobile_phone}
                    onChange={handleChange}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="job-title">Job Title</label>
                  <input
                    id="job-title"
                    name="job_title"
                    type="text"
                    className="form-control"
                    placeholder="e.g. VP of Procurement"
                    value={formData.job_title}
                    onChange={handleChange}
                  />
                </div>
              </div>

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="department">Department</label>
                  <input
                    id="department"
                    name="department"
                    type="text"
                    className="form-control"
                    placeholder="e.g. Operations, IT, Executive"
                    value={formData.department}
                    onChange={handleChange}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="buying-role">Buying Role</label>
                  <select
                    id="buying-role"
                    name="buying_role"
                    className="form-control"
                    value={formData.buying_role}
                    onChange={handleChange}
                  >
                    <option value="">Select Buying Role</option>
                    <option value="DECISION_MAKER">Decision Maker</option>
                    <option value="INFLUENCER">Influencer</option>
                    <option value="BUDGET_HOLDER">Budget Holder</option>
                    <option value="CHAMPION">Champion</option>
                    <option value="END_USER">End User</option>
                    <option value="GATEKEEPER">Gatekeeper</option>
                    <option value="OTHER">Other</option>
                  </select>
                </div>
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="linkedin-url">LinkedIn Profile URL</label>
                <input
                  id="linkedin-url"
                  name="linkedin_url"
                  type="url"
                  className="form-control"
                  placeholder="https://linkedin.com/in/username"
                  value={formData.linkedin_url}
                  onChange={handleChange}
                />
              </div>
            </div>
          </div>

          {/* Section 2: Company Information */}
          <div className="lead-form-card">
            <div className="lead-form-card-header">
              <h3 className="lead-form-card-title">
                <Building2 size={16} color="#38bdf8" />
                <span>Company Information</span>
              </h3>
            </div>
            <div className="form-layout">

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="lead-company">Company Name</label>
                  <input
                    id="lead-company"
                    name="company_name"
                    type="text"
                    className="form-control"
                    placeholder="e.g. Acme Corporation"
                    value={formData.company_name}
                    onChange={handleChange}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="website">Website</label>
                  <input
                    id="website"
                    name="website"
                    type="url"
                    className="form-control"
                    placeholder="https://company.example.com"
                    value={formData.website}
                    onChange={handleChange}
                  />
                </div>
              </div>

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="industry">Industry</label>
                  <input
                    id="industry"
                    name="industry"
                    type="text"
                    className="form-control"
                    placeholder="e.g. SaaS, Manufacturing, Financial"
                    value={formData.industry}
                    onChange={handleChange}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="company-size">Company Size</label>
                  <select
                    id="company-size"
                    name="company_size"
                    className="form-control"
                    value={formData.company_size}
                    onChange={handleChange}
                  >
                    <option value="">Select Size</option>
                    <option value="1-10">1-10 employees</option>
                    <option value="11-50">11-50 employees</option>
                    <option value="51-200">51-200 employees</option>
                    <option value="201-500">201-500 employees</option>
                    <option value="501-1000">501-1000 employees</option>
                    <option value="1000+">1000+ employees</option>
                  </select>
                </div>
              </div>

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="annual-revenue">Annual Revenue (₹)</label>
                  <input
                    id="annual-revenue"
                    name="annual_revenue"
                    type="number"
                    step="0.01"
                    className="form-control"
                    placeholder="e.g. 5000000"
                    value={formData.annual_revenue}
                    onChange={handleChange}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="city">City</label>
                  <input
                    id="city"
                    name="city"
                    type="text"
                    className="form-control"
                    placeholder="e.g. Bengaluru"
                    value={formData.city}
                    onChange={handleChange}
                  />
                </div>
              </div>

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="state">State / Region</label>
                  <input
                    id="state"
                    name="state"
                    type="text"
                    className="form-control"
                    placeholder="e.g. Karnataka"
                    value={formData.state}
                    onChange={handleChange}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="country">Country</label>
                  <input
                    id="country"
                    name="country"
                    type="text"
                    className="form-control"
                    placeholder="e.g. India"
                    value={formData.country}
                    onChange={handleChange}
                  />
                </div>
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="lead-address">Physical Address</label>
                <textarea
                  id="lead-address"
                  name="address"
                  className="form-control"
                  rows={2}
                  placeholder="Building, Street, Suite..."
                  value={formData.address}
                  onChange={handleChange}
                />
              </div>
            </div>
          </div>

          {/* Section 3: Lead Discovery & Scope */}
          <div className="lead-form-card">
            <div className="lead-form-card-header">
              <h3 className="lead-form-card-title">
                <Target size={16} color="#f59e0b" />
                <span>Discovery & Scope</span>
              </h3>
            </div>

            <div className="form-layout">
              <div className="form-group">
                <label className="form-label" htmlFor="decision-maker">Key Decision Maker Name / Title</label>
                <input
                  id="decision-maker"
                  name="decision_maker"
                  type="text"
                  className="form-control"
                  placeholder="e.g. Jane Smith, VP of Finance"
                  value={formData.decision_maker}
                  onChange={handleChange}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="customer-requirements">Customer Requirements / Scope</label>
                <textarea
                  id="customer-requirements"
                  name="customer_requirements"
                  className="form-control"
                  rows={3}
                  placeholder="Key specifications, workflows, and problems they need solved..."
                  value={formData.customer_requirements}
                  onChange={handleChange}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="competitor-info">Competitor Information</label>
                <textarea
                  id="competitor-info"
                  name="competitor_info"
                  className="form-control"
                  rows={2}
                  placeholder="Competitors currently evaluated or incumbency..."
                  value={formData.competitor_info}
                  onChange={handleChange}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="qualification-notes">Qualification Notes</label>
                <textarea
                  id="qualification-notes"
                  name="qualification_notes"
                  className="form-control"
                  rows={2}
                  placeholder="Key takeaways from initial screening..."
                  value={formData.qualification_notes}
                  onChange={handleChange}
                />
              </div>
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN: Pipeline, Products, Assignment & Summary */}
        <div className="lead-form-sidebar">
          {/* Card 1: Pipeline & Deal */}
          <div className="lead-form-card">
            <div className="lead-form-card-header">
              <h3 className="lead-form-card-title">
                <DollarSign size={16} color="#10b981" />
                <span>Pipeline & Deal Stage</span>
              </h3>
            </div>

            <div className="form-layout">
              {pipelines.length > 0 && (
                <div className="form-group">
                  <label className="form-label" htmlFor="lead-pipeline">Sales Pipeline</label>
                  <select
                    id="lead-pipeline"
                    name="pipeline"
                    className="form-control"
                    value={formData.pipeline}
                    onChange={(e) => {
                      const pid = e.target.value;
                      setPipelineManuallyChosen(true);
                      setFormData((prev) => ({ ...prev, pipeline: pid }));
                      loadStagesForPipeline(pid);
                    }}
                  >
                    {pipelines.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.is_default ? `${p.name} (Default)` : `${p.name} (${p.product_name || 'Custom'})`}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="form-group">
                <label className="form-label form-label-required" htmlFor="lead-stage">Pipeline Stage</label>
                <select
                  id="lead-stage"
                  name="stage"
                  className="form-control"
                  value={formData.stage}
                  onChange={handleChange}
                  required
                  aria-invalid={Boolean(errors.stage)}
                >
                  {stages.map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.name}
                    </option>
                  ))}
                </select>
                <FieldError id="lead-stage-error" message={errors.stage} />
              </div>

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="lead-priority">Priority</label>
                  <select
                    id="lead-priority"
                    name="priority"
                    className="form-control"
                    value={formData.priority}
                    onChange={handleChange}
                  >
                    {Object.entries(LEAD_PRIORITY).map(([k, v]) => (
                      <option key={k} value={v}>
                        {v}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="expected-close-date">Close Date</label>
                  <input
                    id="expected-close-date"
                    name="expected_close_date"
                    type="date"
                    className="form-control"
                    value={formData.expected_close_date}
                    onChange={handleChange}
                  />
                </div>
              </div>

              <div className="form-group" style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <label className="form-label" htmlFor="lead-value" style={{ marginBottom: 0 }}>
                    Expected Deal Value (₹)
                  </label>
                  {formData.product_items?.length > 0 && (
                    <span
                      style={{
                        fontSize: '0.72rem',
                        fontWeight: 600,
                        color: 'var(--primary)',
                        background: 'rgba(99, 102, 241, 0.1)',
                        padding: '2px 8px',
                        borderRadius: '12px',
                      }}
                    >
                      {formData.product_items.length} Selected Product{formData.product_items.length > 1 ? 's' : ''}
                    </span>
                  )}
                </div>

                {/* Selected Products Breakdown: Default Price vs Changed Price */}
                {formData.product_items?.length > 0 && (
                  <div
                    style={{
                      border: '1px solid var(--border-subtle)',
                      borderRadius: 'var(--radius-md)',
                      background: 'var(--bg-card-subtle, rgba(255,255,255,0.02))',
                      padding: '0.65rem 0.75rem',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '0.5rem',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.71rem', color: 'var(--text-dim)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '0.35rem' }}>
                      <span>Selected Products Pricing</span>
                      <span>Default vs Changed</span>
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                      {formData.product_items.map((item) => {
                        const defPrice = parseFloat(item.default_price || 0);
                        const curPrice = parseFloat(item.unit_price !== undefined ? item.unit_price : defPrice);
                        const isCustom = Math.abs(curPrice - defPrice) > 0.001;
                        const lineTotal = curPrice * (item.quantity || 1);

                        return (
                          <div
                            key={item.product_id}
                            style={{
                              background: 'var(--bg-surface)',
                              border: isCustom ? '1px solid var(--primary)' : '1px solid var(--border-subtle)',
                              borderRadius: 'var(--radius-sm)',
                              padding: '0.55rem 0.65rem',
                              display: 'flex',
                              flexDirection: 'column',
                              gap: '0.35rem',
                            }}
                          >
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                              <span style={{ fontWeight: 600, fontSize: '0.8125rem', color: 'var(--text-main)' }}>
                                {item.name || `Product #${item.product_id}`} {item.code ? <span style={{ color: 'var(--text-dim)', fontSize: '0.7rem', fontWeight: 500 }}>({item.code})</span> : null}
                              </span>
                              <span style={{ fontSize: '0.77rem', fontWeight: 700, color: 'var(--primary)' }}>
                                Subtotal: {formatCurrency(lineTotal)}
                              </span>
                            </div>

                            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.3fr auto', gap: '0.65rem', alignItems: 'center' }}>
                              {/* Default Price Column */}
                              <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                                <span style={{ fontSize: '0.67rem', fontWeight: 600, color: 'var(--text-dim)' }}>
                                  Default Price:
                                </span>
                                <span style={{ fontSize: '0.8125rem', fontWeight: 700, color: 'var(--warning, #f59e0b)' }}>
                                  {formatCurrency(defPrice)}
                                </span>
                              </div>

                              {/* Changed Price Column */}
                              <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                                  <span style={{ fontSize: '0.67rem', fontWeight: 600, color: isCustom ? 'var(--primary)' : 'var(--text-dim)' }}>
                                    Changed Price (₹):
                                  </span>
                                  {isCustom && (
                                    <button
                                      type="button"
                                      onClick={() => handleResetProductPrice(item.product_id)}
                                      style={{
                                        background: 'transparent',
                                        border: 'none',
                                        padding: 0,
                                        fontSize: '0.65rem',
                                        color: 'var(--text-dim)',
                                        cursor: 'pointer',
                                        textDecoration: 'underline',
                                      }}
                                      title="Reset to default price"
                                    >
                                      Reset
                                    </button>
                                  )}
                                </div>
                                <input
                                  type="number"
                                  min="0"
                                  step="0.01"
                                  className="form-control"
                                  value={item.unit_price !== undefined ? item.unit_price : defPrice}
                                  onChange={(e) => handleProductPriceChange(item.product_id, e.target.value)}
                                  style={{
                                    padding: '2px 6px',
                                    fontSize: '0.8rem',
                                    fontWeight: 700,
                                    height: '28px',
                                    borderColor: isCustom ? 'var(--primary)' : undefined,
                                    color: isCustom ? 'var(--primary)' : 'var(--text-main)',
                                  }}
                                  title="Change unit price for this lead"
                                />
                              </div>

                              {/* Quantity Column */}
                              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: '2px' }}>
                                <span style={{ fontSize: '0.67rem', fontWeight: 600, color: 'var(--text-dim)' }}>
                                  Qty:
                                </span>
                                <span style={{ fontSize: '0.8125rem', fontWeight: 700, color: 'var(--text-main)', padding: '2px 0' }}>
                                  x{item.quantity || 1}
                                </span>
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    {/* Summary row */}
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingTop: '0.35rem', borderTop: '1px dashed var(--border-subtle)', fontSize: '0.73rem' }}>
                      <span style={{ color: 'var(--text-dim)' }}>
                        Catalog Default Total: <strong style={{ color: 'var(--text-muted)' }}>
                          {formatCurrency(formData.product_items.reduce((sum, it) => sum + (parseFloat(it.default_price || 0) * (it.quantity || 1)), 0))}
                        </strong>
                      </span>
                      <span style={{ color: 'var(--primary)', fontWeight: 700 }}>
                        Effective Deal Total: {formatCurrency(formData.expected_value || 0)}
                      </span>
                    </div>
                  </div>
                )}

                <input
                  id="lead-value"
                  name="expected_value"
                  type="number"
                  step="0.01"
                  min="0"
                  className="form-control"
                  value={formData.expected_value}
                  onChange={handleChange}
                  aria-invalid={Boolean(errors.expected_value)}
                />
                <FieldError id="lead-value-error" message={errors.expected_value} />
              </div>

              {isLostStage && (
                <div className="form-group">
                  <label className="form-label form-label-required" htmlFor="lead-lost-reason">
                    Lost Reason (Mandatory when stage is Lost)
                  </label>
                  <textarea
                    id="lead-lost-reason"
                    name="lost_reason"
                    className="form-control"
                    rows={2}
                    placeholder="Reason why this deal was lost..."
                    value={formData.lost_reason}
                    onChange={handleChange}
                    required
                    aria-invalid={Boolean(errors.lost_reason)}
                  />
                  <FieldError id="lead-lost-reason-error" message={errors.lost_reason} />
                </div>
              )}
            </div>
          </div>

          {/* Card 2: Interested Products & Line Items */}
          <div className="lead-form-card">
            <div className="lead-form-card-header">
              <h3 className="lead-form-card-title">
                <Package size={16} color="var(--primary)" />
                <span>Interested Products</span>
              </h3>
            </div>

            <ProductSelector
              selectedProductIds={formData.product_ids || []}
              productItems={formData.product_items || []}
              onChange={(ids, items, totalValue) => {
                let nextPipelineId = formData.pipeline;
                if (!pipelineManuallyChosen && pipelines.length > 0) {
                  const matchingCustomPipe = pipelines.find(
                    (p) => !p.is_default && p.product && ids.some((idVal) => Number(idVal) === Number(p.product))
                  );
                  const defPipe = pipelines.find((p) => p.is_default);
                  const autoPipeId = matchingCustomPipe ? matchingCustomPipe.id : defPipe?.id;
                  if (autoPipeId && String(autoPipeId) !== String(formData.pipeline)) {
                    nextPipelineId = autoPipeId;
                    loadStagesForPipeline(autoPipeId);
                  }
                }
                setFormData((prev) => ({
                  ...prev,
                  pipeline: nextPipelineId,
                  product_ids: ids,
                  product_items: items,
                  expected_value: totalValue !== undefined ? Number(totalValue).toFixed(2) : prev.expected_value,
                }));
                if (errors.expected_value) {
                  setErrors((prev) => ({ ...prev, expected_value: '' }));
                }
              }}
              onTotalValueChange={(total) => {
                setFormData((prev) => ({
                  ...prev,
                  expected_value: Number(total).toFixed(2),
                }));
                if (errors.expected_value) {
                  setErrors((prev) => ({ ...prev, expected_value: '' }));
                }
              }}
            />
          </div>

          {/* Card 3: Ownership & Qualification Criteria */}
          <div className="lead-form-card">
            <div className="lead-form-card-header">
              <h3 className="lead-form-card-title">
                <Sparkles size={16} color="#06b6d4" />
                <span>Qualification & Source</span>
              </h3>
            </div>

            <div className="form-layout">
              {canAssignLeads && (
                <div className="form-group">
                  <label className="form-label" htmlFor="lead-assigned">Assigned Representative</label>
                  <select
                    id="lead-assigned"
                    name="assigned_to"
                    className="form-control"
                    value={formData.assigned_to}
                    onChange={handleChange}
                  >
                    <option value="">✨ Auto-Assign via Salesman Rules</option>
                    {users
                      .filter((u) => u.is_active && u.role === 'EXECUTIVE')
                      .map((u) => (
                        <option key={u.id} value={u.id}>
                          {u.first_name || u.last_name ? `${u.first_name} ${u.last_name}` : u.email}
                        </option>
                      ))}
                  </select>
                </div>
              )}

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="lead-type">Lead Type</label>
                  <select
                    id="lead-type"
                    name="lead_type"
                    className="form-control"
                    value={formData.lead_type}
                    onChange={handleChange}
                  >
                    <option value="INBOUND">Inbound</option>
                    <option value="OUTBOUND">Outbound</option>
                    <option value="REFERRAL">Referral</option>
                    <option value="PARTNER">Partner</option>
                    <option value="EVENT">Event / Trade Show</option>
                    <option value="EXISTING_CUSTOMER">Existing Customer</option>
                    <option value="OTHER">Other</option>
                  </select>
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="lead-source">Lead Source</label>
                  <select
                    id="lead-source"
                    name="source"
                    className="form-control"
                    value={formData.source}
                    onChange={handleChange}
                  >
                    <option value="">Select Source</option>
                    {sources.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="lead-score">Lead Score (0-100)</label>
                  <input
                    id="lead-score"
                    name="lead_score"
                    type="number"
                    min="0"
                    max="100"
                    className="form-control"
                    value={formData.lead_score}
                    onChange={handleChange}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="buying-intent">Buying Intent</label>
                  <select
                    id="buying-intent"
                    name="buying_intent"
                    className="form-control"
                    value={formData.buying_intent}
                    onChange={handleChange}
                  >
                    <option value="HIGH">High Intent</option>
                    <option value="MEDIUM">Medium Intent</option>
                    <option value="LOW">Low Intent</option>
                  </select>
                </div>
              </div>

              <div className="form-grid-2">
                <div className="form-group">
                  <label className="form-label" htmlFor="estimated-budget">Estimated Budget (₹)</label>
                  <input
                    id="estimated-budget"
                    name="estimated_budget"
                    type="number"
                    step="0.01"
                    min="0"
                    className="form-control"
                    placeholder="e.g. 50000"
                    value={formData.estimated_budget}
                    onChange={handleChange}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="purchasing-timeline">Timeline</label>
                  <select
                    id="purchasing-timeline"
                    name="purchasing_timeline"
                    className="form-control"
                    value={formData.purchasing_timeline}
                    onChange={handleChange}
                  >
                    <option value="">Select Timeline</option>
                    <option value="IMMEDIATE">Immediate (&lt; 1 mo)</option>
                    <option value="1_3_MONTHS">This Quarter (1-3 mo)</option>
                    <option value="3_6_MONTHS">Next Quarter (3-6 mo)</option>
                    <option value="6_12_MONTHS">Future (&gt; 6 mo)</option>
                  </select>
                </div>
              </div>
            </div>
          </div>

          {/* Card 4: Live Summary & Action Buttons */}
          <div className="lead-form-card" style={{ background: 'var(--bg-surface-elevated, var(--bg-surface))' }}>
            <div className="lead-summary-preview">
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <span style={{ fontSize: '0.75rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em', color: 'var(--text-dim)' }}>
                  Deal Preview
                </span>
                <span style={{ fontSize: '1.05rem', fontWeight: 800, color: 'var(--success, #10b981)' }}>
                  {formatCurrency(formData.expected_value || 0)}
                </span>
              </div>

              <div style={{ fontSize: '0.9375rem', fontWeight: 700, color: 'var(--text-main)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {(formData.first_name || formData.last_name)
                  ? `${formData.first_name} ${formData.last_name}`.trim()
                  : formData.name || 'New Prospect'}
              </div>

              {formData.company_name && (
                <div style={{ fontSize: '0.8125rem', color: 'var(--text-dim)', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                  <Building2 size={13} />
                  <span>{formData.company_name}</span>
                </div>
              )}

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap', marginTop: '0.25rem' }}>
                {selectedStageObj?.name && (
                  <span className="badge badge-secondary" style={{ fontSize: '0.7rem' }}>
                    {selectedStageObj.name}
                  </span>
                )}
                {formData.priority && (
                  <PriorityBadge priority={formData.priority} />
                )}
                {formData.product_ids?.length > 0 && (
                  <span className="badge badge-primary" style={{ fontSize: '0.7rem' }}>
                    {formData.product_ids.length} Product{formData.product_ids.length > 1 ? 's' : ''}
                  </span>
                )}
              </div>

              {formData.product_items?.length > 0 && (
                <div style={{ marginTop: '0.5rem', paddingTop: '0.5rem', borderTop: '1px dashed var(--border-subtle)', display: 'flex', flexDirection: 'column', gap: '0.25rem', fontSize: '0.72rem' }}>
                  <span style={{ color: 'var(--text-dim)', fontWeight: 600 }}>Selected Deal Items:</span>
                  {formData.product_items.map((it) => (
                    <div key={it.product_id} style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--text-muted)' }}>
                      <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '170px' }}>
                        {it.name || `Product #${it.product_id}`} (x{it.quantity || 1})
                      </span>
                      <span style={{ fontWeight: 600, color: 'var(--text-main)', flexShrink: 0 }}>
                        {formatCurrency((parseFloat(it.unit_price) || 0) * (it.quantity || 1))}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.625rem', marginTop: '1.25rem' }}>
              <button
                type="submit"
                className="btn btn-primary"
                disabled={loading}
                style={{ width: '100%', justifyContent: 'center', padding: '0.75rem 1rem', fontSize: '0.9375rem', fontWeight: 600 }}
              >
                {loading ? <Loader2 size={16} className="spinner" /> : <Save size={16} />}
                <span>{loading ? 'Creating Lead...' : 'Create Lead'}</span>
              </button>

              <Link
                to="/leads"
                className="btn btn-secondary"
                style={{ width: '100%', justifyContent: 'center' }}
              >
                Cancel
              </Link>
            </div>
          </div>
        </div>
      </form>

      {/* Processing Animation Modal Overlay */}
      {loading && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            backgroundColor: 'rgba(11, 15, 23, 0.78)',
            backdropFilter: 'blur(8px)',
            WebkitBackdropFilter: 'blur(8px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 9999,
            padding: '1rem',
          }}
        >
          <div
            className="card"
            style={{
              maxWidth: '440px',
              width: '100%',
              padding: '2.25rem 2rem',
              textAlign: 'center',
              background: 'var(--surface-color, #131a26)',
              border: '1px solid rgba(99, 102, 241, 0.3)',
              boxShadow: '0 25px 60px rgba(0, 0, 0, 0.7), 0 0 40px rgba(99, 102, 241, 0.2)',
              borderRadius: '18px',
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              gap: '1.25rem',
            }}
          >
            {/* Animated Rotating Gradient Ring / Checkmark */}
            <div
              style={{
                position: 'relative',
                width: '74px',
                height: '74px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              {processingStep === 3 ? (
                <div
                  style={{
                    width: '64px',
                    height: '64px',
                    borderRadius: '50%',
                    background: 'rgba(34, 197, 94, 0.15)',
                    border: '2px solid var(--success, #22c55e)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: 'var(--success, #22c55e)',
                  }}
                >
                  <CheckCircle2 size={36} />
                </div>
              ) : (
                <>
                  <div
                    style={{
                      position: 'absolute',
                      inset: 0,
                      borderRadius: '50%',
                      border: '3px solid transparent',
                      borderTopColor: '#6366f1',
                      borderRightColor: '#3b82f6',
                      animation: 'spin 0.9s linear infinite',
                    }}
                  />
                  <div
                    style={{
                      width: '54px',
                      height: '54px',
                      borderRadius: '50%',
                      background: 'rgba(99, 102, 241, 0.12)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      color: '#818cf8',
                    }}
                  >
                    <UserCheck size={28} className="animate-pulse" />
                  </div>
                </>
              )}
            </div>

            {/* Title & Status */}
            <div>
              <h3 style={{ fontSize: '1.25rem', fontWeight: 700, margin: '0 0 0.4rem 0', color: 'var(--text-main, #fff)' }}>
                {processingStep === 3 ? 'Lead Created Successfully!' : 'Creating & Routing Lead...'}
              </h3>
              <p className="text-dim" style={{ fontSize: '0.875rem', margin: 0 }}>
                {processingStep === 3
                  ? 'Redirecting to prospect profile...'
                  : 'Applying intelligent routing & auto-assigning to staff'}
              </p>
            </div>

            {/* Step Indicators */}
            <div
              style={{
                width: '100%',
                display: 'flex',
                flexDirection: 'column',
                gap: '0.75rem',
                textAlign: 'left',
                backgroundColor: 'rgba(255, 255, 255, 0.03)',
                padding: '1rem',
                borderRadius: '12px',
                border: '1px solid rgba(255, 255, 255, 0.06)',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', fontSize: '0.85rem' }}>
                {processingStep >= 1 ? (
                  <CheckCircle2 size={16} className="text-success" />
                ) : (
                  <Loader2 size={16} className="animate-spin text-primary" />
                )}
                <span style={{ color: processingStep >= 1 ? 'var(--text-main)' : 'var(--text-dim)', fontWeight: processingStep === 0 ? 600 : 400 }}>
                  1. Validating Prospect Information
                </span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', fontSize: '0.85rem' }}>
                {processingStep >= 2 ? (
                  <CheckCircle2 size={16} className="text-success" />
                ) : processingStep === 1 ? (
                  <Loader2 size={16} className="animate-spin text-primary" />
                ) : (
                  <div style={{ width: 16, height: 16, borderRadius: '50%', border: '2px solid rgba(255,255,255,0.2)' }} />
                )}
                <span style={{ color: processingStep >= 1 ? 'var(--text-main)' : 'var(--text-dim)', fontWeight: processingStep === 1 ? 600 : 400 }}>
                  2. Auto-Assigning to Sales Staff
                </span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', fontSize: '0.85rem' }}>
                {processingStep >= 3 ? (
                  <CheckCircle2 size={16} className="text-success" />
                ) : processingStep === 2 ? (
                  <Loader2 size={16} className="animate-spin text-primary" />
                ) : (
                  <div style={{ width: 16, height: 16, borderRadius: '50%', border: '2px solid rgba(255,255,255,0.2)' }} />
                )}
                <span style={{ color: processingStep >= 2 ? 'var(--text-main)' : 'var(--text-dim)', fontWeight: processingStep === 2 ? 600 : 400 }}>
                  3. Generating Stage Tasks & Notifications
                </span>
              </div>
            </div>

            {/* Dynamic Progress Bar */}
            <div
              style={{
                width: '100%',
                height: '6px',
                background: 'rgba(255, 255, 255, 0.08)',
                borderRadius: '3px',
                overflow: 'hidden',
              }}
            >
              <div
                style={{
                  height: '100%',
                  background:
                    processingStep === 3
                      ? 'var(--success, #22c55e)'
                      : 'linear-gradient(90deg, #3b82f6, #6366f1)',
                  width:
                    processingStep === 0
                      ? '30%'
                      : processingStep === 1
                        ? '65%'
                        : processingStep === 2
                          ? '90%'
                          : '100%',
                  transition: 'width 0.35s cubic-bezier(0.16, 1, 0.3, 1), background-color 0.3s ease',
                }}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default LeadCreate;
