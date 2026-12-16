import React, { useEffect, useState } from 'react';
import { Globe, RefreshCw, Copy, KeyRound, CheckCircle2, AlertCircle } from 'lucide-react';
import { leadApi } from '../api/leadApi';
import { useToast } from '../context/ToastContext';
import { extractErrorMessage } from '../utils/validation';
import { formatDateTime } from '../utils/formatters';

export const WebsiteSyncManager = () => {
  const { showToast } = useToast();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [rotating, setRotating] = useState(false);
  const [settings, setSettings] = useState(null);
  const [newSecret, setNewSecret] = useState('');

  const fetchSettings = async () => {
    setLoading(true);
    try {
      const res = await leadApi.getWebsiteSyncSettings();
      setSettings(res);
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to load website sync settings'), 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSettings();
  }, []);

  const handleToggleEnabled = async () => {
    if (!settings) return;
    setSaving(true);
    try {
      const res = await leadApi.updateWebsiteSyncSettings({ enabled: !settings.enabled });
      setSettings(res);
      showToast(`Website sync ${res.enabled ? 'enabled' : 'disabled'}.`, 'success');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to update sync status'), 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleRegenerateSecret = async () => {
    if (!window.confirm('Regenerate the website sync secret? The previous secret will stop working immediately.')) {
      return;
    }
    setRotating(true);
    try {
      const res = await leadApi.regenerateWebsiteSyncSecret();
      setNewSecret(res.secret);
      setSettings((prev) => ({
        ...prev,
        secret_preview: res.secret_preview,
        secret_rotated_at: res.secret_rotated_at,
      }));
      showToast('New website sync secret generated. Copy it now—it is shown only once.', 'success');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to regenerate secret'), 'error');
    } finally {
      setRotating(false);
    }
  };

  const copySecret = () => {
    if (!newSecret) return;
    navigator.clipboard.writeText(newSecret);
    showToast('Secret copied to clipboard.', 'success');
  };

  if (loading) {
    return <div className="card" style={{ padding: '1.5rem' }}>Loading website sync settings...</div>;
  }

  return (
    <div className="card" style={{ padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
          <Globe size={20} color="var(--primary)" />
          <div>
            <h3 style={{ margin: 0 }}>entaura.ai Website Sync</h3>
            <p style={{ margin: '0.15rem 0 0', fontSize: '0.82rem', color: 'var(--text-dim)' }}>
              Server-to-server sync endpoint: <code>POST /api/leads/website-sync/</code>
            </p>
          </div>
        </div>

        <button
          type="button"
          className={`btn ${settings?.enabled ? 'btn-primary' : 'btn-secondary'}`}
          onClick={handleToggleEnabled}
          disabled={saving}
        >
          {settings?.enabled ? 'Sync Enabled (Click to Disable)' : 'Sync Disabled (Click to Enable)'}
        </button>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '0.85rem' }}>
        <div style={{ padding: '0.85rem', borderRadius: '10px', background: 'var(--bg-surface-elevated)', border: '1px solid var(--border-subtle)' }}>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-dim)' }}>Rows Received (24h)</div>
          <div style={{ fontSize: '1.35rem', fontWeight: 700, marginTop: '0.2rem' }}>{settings?.rows_received_24h ?? 0}</div>
        </div>
        <div style={{ padding: '0.85rem', borderRadius: '10px', background: 'var(--bg-surface-elevated)', border: '1px solid var(--border-subtle)' }}>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-dim)' }}>Last Success</div>
          <div style={{ fontSize: '0.9rem', fontWeight: 600, marginTop: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
            <CheckCircle2 size={14} color="var(--success)" />
            <span>{settings?.last_success_at ? formatDateTime(settings.last_success_at) : 'Never'}</span>
          </div>
        </div>
        <div style={{ padding: '0.85rem', borderRadius: '10px', background: 'var(--bg-surface-elevated)', border: '1px solid var(--border-subtle)' }}>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-dim)' }}>Last Error</div>
          <div style={{ fontSize: '0.82rem', marginTop: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
            <AlertCircle size={14} color={settings?.last_error_at ? 'var(--danger)' : 'var(--text-dim)'} />
            <span>{settings?.last_error_at ? `${formatDateTime(settings.last_error_at)} — ${settings.last_error}` : 'None'}</span>
          </div>
        </div>
      </div>

      <div style={{ padding: '1rem', borderRadius: '10px', background: 'var(--bg-surface-elevated)', border: '1px solid var(--border-subtle)', display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <KeyRound size={16} color="var(--primary)" />
            <strong>Webhook Secret (<code>X-Webhook-Secret</code>)</strong>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={handleRegenerateSecret}
            disabled={rotating}
          >
            <RefreshCw size={13} />
            <span>{rotating ? 'Regenerating...' : 'Regenerate Secret'}</span>
          </button>
        </div>

        <div style={{ fontSize: '0.82rem', color: 'var(--text-dim)' }}>
          Current preview: <code>{settings?.secret_preview || 'Not generated yet'}</code>
          {settings?.secret_rotated_at && (
            <span> · Rotated {formatDateTime(settings.secret_rotated_at)}</span>
          )}
        </div>

        {newSecret && (
          <div style={{ padding: '0.75rem', borderRadius: '8px', background: 'var(--success-bg)', border: '1px solid var(--success)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
            <div>
              <div style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--success)' }}>New Secret (shown once — copy now):</div>
              <code style={{ fontSize: '0.84rem', wordBreak: 'break-all' }}>{newSecret}</code>
            </div>
            <button type="button" className="btn btn-primary btn-sm" onClick={copySecret}>
              <Copy size={13} />
              <span>Copy</span>
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

export default WebsiteSyncManager;
