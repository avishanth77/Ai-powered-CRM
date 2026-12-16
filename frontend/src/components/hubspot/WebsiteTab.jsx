import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Globe,
  CheckCircle2,
  Calendar,
  ExternalLink,
  AlertTriangle,
  Building2,
  Trash2,
  MessageSquare,
  ShieldAlert,
} from 'lucide-react';
import { leadApi } from '../../api/leadApi';
import { useToast } from '../../context/ToastContext';
import { extractErrorMessage } from '../../utils/validation';
import { formatDateTime } from '../../utils/formatters';

const TouchCard = ({ title, touch }) => (
  <div className="hs-card" style={{ margin: 0 }}>
    <div className="hs-card-header">
      <h4 className="hs-card-title" style={{ fontSize: '0.88rem' }}>{title}</h4>
      {touch?.at && (
        <span style={{ fontSize: '0.75rem', color: 'var(--text-dim)' }}>{formatDateTime(touch.at)}</span>
      )}
    </div>
    <div className="hs-card-body" style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem', fontSize: '0.82rem' }}>
      <div><strong>Channel:</strong> {touch?.channel || '—'}</div>
      <div><strong>UTM Source / Medium:</strong> {touch?.utm_source || '—'} / {touch?.utm_medium || '—'}</div>
      <div><strong>UTM Campaign:</strong> {touch?.utm_campaign || '—'}</div>
      <div><strong>Landing Page:</strong> {touch?.landing_page || '—'}</div>
      <div><strong>Referrer:</strong> {touch?.referrer_host || '—'}</div>
      <div><strong>Click ID (gclid/fbclid):</strong> {touch?.click_id ? 'Yes' : 'No'}</div>
    </div>
  </div>
);

export const WebsiteTab = ({
  lead,
  canManage = false,
  onScheduleFollowup,
  onLeadUpdated,
}) => {
  const { showToast } = useToast();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [markingId, setMarkingId] = useState(null);
  const [removing, setRemoving] = useState(false);

  const fetchWebsiteData = async () => {
    if (!lead?.id) return;
    setLoading(true);
    try {
      const res = await leadApi.getLeadWebsite(lead.id);
      setData(res);
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to load website details'), 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchWebsiteData();
  }, [lead?.id]);

  const handleMarkHandled = async (inquiryId) => {
    setMarkingId(inquiryId);
    try {
      await leadApi.markWebsiteInquiryHandled(inquiryId);
      showToast('Enquiry marked as handled.', 'success');
      fetchWebsiteData();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to mark enquiry handled'), 'error');
    } finally {
      setMarkingId(null);
    }
  };

  const handleRemoveWebsiteData = async () => {
    if (!window.confirm('Remove website profile and enquiries for this lead? Sales notes and lead record will remain.')) {
      return;
    }
    setRemoving(true);
    try {
      await leadApi.removeLeadWebsiteData(lead.id);
      showToast('Website data removed for this lead.', 'success');
      fetchWebsiteData();
      if (onLeadUpdated) onLeadUpdated();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to remove website data'), 'error');
    } finally {
      setRemoving(false);
    }
  };

  if (loading) {
    return <div className="card" style={{ padding: '1.5rem' }}>Loading website details...</div>;
  }

  const profile = data?.profile;
  const enquiries = data?.enquiries || [];
  const colleagues = data?.colleagues || [];
  const leadsSharing = data?.leads_sharing_profile || [];
  const possibleDup = data?.possible_duplicate;
  const isNonOutside = profile && ['internal', 'test', 'spam'].includes(profile.classification);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      {/* Banners */}
      {isNonOutside && (
        <div
          className="card"
          style={{
            padding: '0.85rem 1rem',
            borderColor: 'var(--warning)',
            background: 'var(--warning-bg)',
            display: 'flex',
            alignItems: 'center',
            gap: '0.6rem',
          }}
        >
          <ShieldAlert size={18} color="var(--warning)" />
          <span>
            <strong>Not an outside lead:</strong> This website profile is classified as <strong>{profile.classification}</strong>.
          </span>
        </div>
      )}

      {possibleDup && (
        <div
          className="card"
          style={{
            padding: '0.85rem 1rem',
            borderColor: 'var(--warning)',
            background: 'var(--warning-bg)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '0.6rem',
            flexWrap: 'wrap',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
            <AlertTriangle size={18} color="var(--warning)" />
            <span>
              <strong>Possible duplicate:</strong> Matches phone or company domain of{' '}
              <strong>{possibleDup.name}</strong> ({possibleDup.email || 'no email'}).
            </span>
          </div>
          {possibleDup.lead_id && (
            <Link to={`/leads/${possibleDup.lead_id}`} className="btn btn-secondary btn-sm">
              View Lead #{possibleDup.lead_id}
            </Link>
          )}
        </div>
      )}

      {data?.website_deleted_flag && (
        <div className="card" style={{ padding: '0.85rem 1rem', borderColor: 'var(--danger)', background: 'var(--danger-bg)' }}>
          <strong>Website Data Deleted:</strong> The visitor requested deletion on entaura.ai. Website profile and enquiries were removed.
        </div>
      )}

      {/* Profile Overview */}
      {profile && (
        <div className="hs-card">
          <div className="hs-card-header">
            <h3 className="hs-card-title">
              <Globe size={16} color="var(--primary)" />
              <span>entaura.ai Website Profile</span>
              <span className="badge badge-secondary" style={{ textTransform: 'capitalize' }}>
                {profile.classification}
              </span>
            </h3>
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
              {data?.website_dashboard_url && (
                <a
                  href={data.website_dashboard_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-secondary btn-sm"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}
                >
                  <ExternalLink size={13} />
                  <span>Website Dashboard</span>
                </a>
              )}
              {canManage && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  style={{ color: 'var(--danger)' }}
                  onClick={handleRemoveWebsiteData}
                  disabled={removing}
                >
                  <Trash2 size={13} />
                  <span>{removing ? 'Removing...' : 'Remove website data'}</span>
                </button>
              )}
            </div>
          </div>

          <div className="hs-card-body" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.6rem', alignItems: 'center', fontSize: '0.83rem' }}>
              <span className="badge badge-secondary">First Capture: {profile.first_capture_method || '—'}</span>
              <span className="badge badge-secondary">Latest Capture: {profile.last_capture_method || '—'}</span>
              <span className="badge badge-secondary">Auth: {profile.auth_method || '—'}</span>
              <span className={`badge ${profile.email_verified ? 'badge-success' : 'badge-warning'}`}>
                {profile.email_verified ? 'Email Verified' : 'Email Unverified'}
              </span>
              <span className={`badge ${profile.updates_opt_in ? 'badge-success' : 'badge-secondary'}`}>
                Updates Opt-in: {profile.updates_opt_in ? 'Yes' : 'No'}
              </span>
              <span className={`badge ${profile.whatsapp_ok ? 'badge-success' : 'badge-warning'}`}>
                WhatsApp OK: {profile.whatsapp_ok ? 'Yes' : 'No'}
              </span>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '0.85rem' }}>
              <TouchCard title="First Touch" touch={profile.first_touch} />
              <TouchCard title="Latest Touch" touch={profile.latest_touch} />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '0.85rem', fontSize: '0.83rem' }}>
              <div>
                <strong>Products Interested:</strong>{' '}
                {profile.products_interest?.length ? profile.products_interest.join(', ') : '—'}
              </div>
              <div>
                <strong>Also Viewed:</strong>{' '}
                {profile.products_viewed?.length ? profile.products_viewed.join(', ') : '—'}
              </div>
              <div>
                <strong>Submissions / Sign-ins:</strong> {profile.submissions} / {profile.sign_in_count}
              </div>
              <div>
                <strong>Time Zone:</strong> {profile.time_zone || '—'}
              </div>
            </div>

            {profile.chat_answers && Object.keys(profile.chat_answers).length > 0 && (
              <div>
                <strong style={{ fontSize: '0.84rem' }}>Chat Qualification Answers:</strong>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '0.5rem', marginTop: '0.45rem' }}>
                  {Object.entries(profile.chat_answers).map(([k, v]) => (
                    <div key={k} style={{ padding: '0.5rem 0.65rem', background: 'var(--bg-surface-elevated)', borderRadius: '8px', border: '1px solid var(--border-subtle)', fontSize: '0.8rem' }}>
                      <div style={{ color: 'var(--text-dim)', textTransform: 'capitalize', fontSize: '0.72rem' }}>{k}</div>
                      <div style={{ fontWeight: 600 }}>{String(v)}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Enquiries */}
      <div className="hs-card">
        <div className="hs-card-header">
          <h3 className="hs-card-title">
            <MessageSquare size={16} color="var(--primary)" />
            <span>Website Enquiries &amp; Bookings ({enquiries.length})</span>
          </h3>
        </div>
        <div className="hs-card-body" style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {enquiries.length === 0 ? (
            <p style={{ margin: 0, color: 'var(--text-dim)', fontSize: '0.84rem' }}>No enquiries recorded.</p>
          ) : (
            enquiries.map((inq) => (
              <div
                key={inq.id}
                style={{
                  padding: '0.85rem',
                  borderRadius: '10px',
                  border: '1px solid var(--border-subtle)',
                  background: 'var(--bg-surface-elevated)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '0.45rem',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <span className="badge badge-primary" style={{ textTransform: 'capitalize' }}>
                      {inq.kind.replace(/_/g, ' ')}
                    </span>
                    <span style={{ fontSize: '0.78rem', color: 'var(--text-dim)' }}>
                      {formatDateTime(inq.occurred_at || inq.created_at)}
                    </span>
                    {inq.meeting_at && (
                      <span className="badge badge-info">Meeting: {formatDateTime(inq.meeting_at)}</span>
                    )}
                  </div>
                  <div style={{ display: 'flex', gap: '0.45rem' }}>
                    {inq.handled ? (
                      <span className="badge badge-success">
                        <CheckCircle2 size={12} style={{ marginRight: '3px' }} />
                        Handled{inq.handled_by_name ? ` by ${inq.handled_by_name}` : ''}
                      </span>
                    ) : (
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => handleMarkHandled(inq.id)}
                        disabled={markingId === inq.id}
                      >
                        <CheckCircle2 size={13} />
                        <span>{markingId === inq.id ? 'Marking...' : 'Mark handled'}</span>
                      </button>
                    )}
                    {onScheduleFollowup && (
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={onScheduleFollowup}
                      >
                        <Calendar size={13} />
                        <span>Create follow-up</span>
                      </button>
                    )}
                  </div>
                </div>
                {inq.message && <div style={{ fontSize: '0.85rem' }}>{inq.message}</div>}
                <div style={{ fontSize: '0.76rem', color: 'var(--text-dim)', display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
                  <span>Page: {inq.page_url || '—'}</span>
                  {inq.products?.length > 0 && <span>Products: {inq.products.join(', ')}</span>}
                  {inq.interests?.length > 0 && <span>Interests: {inq.interests.join(', ')}</span>}
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Others from this company & Leads sharing profile */}
      {(colleagues.length > 0 || leadsSharing.length > 1) && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1rem' }}>
          {colleagues.length > 0 && (
            <div className="hs-card" style={{ margin: 0 }}>
              <div className="hs-card-header">
                <h4 className="hs-card-title">
                  <Building2 size={15} color="var(--primary)" />
                  <span>Others from this company ({colleagues.length})</span>
                </h4>
              </div>
              <div className="hs-card-body" style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', fontSize: '0.82rem' }}>
                {colleagues.map((c) => (
                  <div key={c.contact_id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div>
                      <strong>{c.name}</strong> <span style={{ color: 'var(--text-dim)' }}>({c.email || 'no email'})</span>
                    </div>
                    {c.lead_id && (
                      <Link to={`/leads/${c.lead_id}`} className="btn btn-secondary btn-sm">
                        Lead #{c.lead_id}
                      </Link>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {leadsSharing.length > 1 && (
            <div className="hs-card" style={{ margin: 0 }}>
              <div className="hs-card-header">
                <h4 className="hs-card-title">Leads Sharing This Profile ({leadsSharing.length})</h4>
              </div>
              <div className="hs-card-body" style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', fontSize: '0.82rem' }}>
                {leadsSharing.map((l) => (
                  <div key={l.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span>{l.name} ({l.stage_name || '—'})</span>
                    <Link to={`/leads/${l.id}`} className="btn btn-secondary btn-sm">
                      Open
                    </Link>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

    </div>
  );
};

export default WebsiteTab;
