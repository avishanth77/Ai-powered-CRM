import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  Bot,
  User,
  Sparkles,
  ExternalLink,
  Globe,
  MessageSquare,
  Clock,
  Tag,
  Package,
  Hash,
  Mail,
  Phone,
  Search,
  Copy,
  Check,
  ChevronDown,
  ChevronUp,
  RefreshCw,
} from 'lucide-react';
import { formatDateTime, formatRelativeTime } from '../../utils/formatters';
import '../../styles/website_chat.css';

const getInitials = (name) => {
  const parts = String(name || 'Visitor').trim().split(/\s+/);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return parts[0].slice(0, 2).toUpperCase();
};

export const HubSpotWebsiteChatTab = ({ sessions = [], lead, onRefresh }) => {
  const [selectedSessionId, setSelectedSessionId] = useState(null);
  const [sessionSearch, setSessionSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('all'); // 'all' | 'visitor'
  const [briefExpanded, setBriefExpanded] = useState(true);
  const [copiedTranscript, setCopiedTranscript] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const threadRef = useRef(null);
  const prevStateRef = useRef({ sessionId: null, msgCount: 0 });

  useEffect(() => {
    if (sessions.length > 0) {
      const stillExists = sessions.some((s) => s.id === selectedSessionId);
      if (!stillExists) {
        setSelectedSessionId(sessions[0].id);
      }
    } else {
      setSelectedSessionId(null);
    }
  }, [sessions, selectedSessionId]);

  const filteredSessions = useMemo(() => {
    const q = sessionSearch.trim().toLowerCase();
    if (!q) return sessions;
    return sessions.filter((s) => {
      const msgText = Array.isArray(s.messages)
        ? s.messages.map((m) => m.text || '').join(' ').toLowerCase()
        : '';
      return (
        (s.source || '').toLowerCase().includes(q) ||
        (s.detected_intent || '').toLowerCase().includes(q) ||
        (s.ai_summary || '').toLowerCase().includes(q) ||
        (s.product_name || '').toLowerCase().includes(q) ||
        (s.session_id || '').toLowerCase().includes(q) ||
        msgText.includes(q)
      );
    });
  }, [sessions, sessionSearch]);

  if (!sessions || sessions.length === 0) {
    return (
      <div className="wc-empty">
        <div className="wc-empty-icon">
          <Bot size={26} />
        </div>
        <h3 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 700, color: 'var(--text-main)' }}>
          No website chat sessions yet
        </h3>
        <p style={{ margin: 0, fontSize: '0.86rem', color: 'var(--text-dim)', maxWidth: '460px', lineHeight: 1.55 }}>
          Chats captured from integrated website AI chatbots (configured per product in Settings → Products) will appear
          here with their AI summary, intent, and full message transcript.
        </p>
      </div>
    );
  }

  const activeSession =
    sessions.find((s) => s.id === selectedSessionId) || filteredSessions[0] || sessions[0];
  const activeId = activeSession?.id ?? null;
  const allMessages = Array.isArray(activeSession?.messages) ? activeSession.messages : [];
  const visibleMessages =
    roleFilter === 'visitor' ? allMessages.filter((m) => m.role !== 'bot') : allMessages;
  const visitorDisplayName = activeSession?.visitor_name || lead?.name || 'Website Visitor';

  // Auto-scroll to newest messages when session changes or new messages arrive
  useEffect(() => {
    const el = threadRef.current;
    if (!el || !activeId) return;
    const prev = prevStateRef.current;
    const sessionChanged = prev.sessionId !== activeId;
    const messageAdded = prev.sessionId === activeId && allMessages.length > prev.msgCount;
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 140;

    if (sessionChanged || (messageAdded && nearBottom)) {
      el.scrollTop = el.scrollHeight;
    }
    prevStateRef.current = { sessionId: activeId, msgCount: allMessages.length };
  }, [activeId, allMessages.length]);

  const handleManualRefresh = async () => {
    if (!onRefresh || refreshing) return;
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  };

  const handleCopyTranscript = async () => {
    const lines = [
      `Source: ${activeSession.source || 'Website Chat'}`,
      `Session: ${activeSession.session_id}`,
      `Visitor: ${visitorDisplayName}${activeSession.visitor_email ? ` <${activeSession.visitor_email}>` : ''}`,
      activeSession.detected_intent ? `Intent: ${activeSession.detected_intent}` : null,
      activeSession.ai_summary ? `AI Summary: ${activeSession.ai_summary}` : null,
      '',
      ...allMessages.map((m) => {
        const speaker = m.role === 'bot' ? (activeSession.source || 'AI Bot') : visitorDisplayName;
        const ts = m.timestamp ? ` [${formatDateTime(m.timestamp)}]` : '';
        return `${speaker}${ts}: ${m.text}`;
      }),
    ].filter((line) => line !== null);

    try {
      await navigator.clipboard.writeText(lines.join('\n'));
      setCopiedTranscript(true);
      setTimeout(() => setCopiedTranscript(false), 2000);
    } catch {}
  };

  return (
    <div className="wc-shell">
      {/* Left Rail: Chat Sessions */}
      <aside className="wc-rail" aria-label="Chat sessions">
        <div className="wc-rail-header">
          <div className="wc-rail-title-row">
            <h3 className="wc-rail-title">
              <MessageSquare size={15} color="var(--primary)" />
              <span>Chat sessions</span>
            </h3>
            <span className="wc-count-pill">{sessions.length}</span>
          </div>

          {sessions.length > 1 && (
            <div className="wc-search-wrap">
              <Search size={13} className="wc-search-icon" />
              <input
                type="text"
                className="wc-search-input"
                placeholder="Filter by intent, text, source..."
                value={sessionSearch}
                onChange={(e) => setSessionSearch(e.target.value)}
              />
            </div>
          )}
        </div>

        <div className="wc-rail-list">
          {filteredSessions.length === 0 ? (
            <div style={{ padding: '1.25rem 0.75rem', textAlign: 'center', fontSize: '0.8rem', color: 'var(--text-dim)' }}>
              No sessions match "{sessionSearch}".
            </div>
          ) : (
            filteredSessions.map((s) => {
              const isSelected = s.id === activeSession.id;
              const msgCount = s.message_count ?? (Array.isArray(s.messages) ? s.messages.length : 0);
              const previewText =
                s.ai_summary ||
                (Array.isArray(s.messages) && s.messages[s.messages.length - 1]?.text) ||
                'No summary captured';
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setSelectedSessionId(s.id)}
                  className={`wc-session-item ${isSelected ? 'active' : ''}`}
                >
                  <div className="wc-session-top">
                    <span className="wc-source-tag">
                      <Bot size={11} />
                      <span>{s.source || 'Website Chat'}</span>
                    </span>
                    <span className="wc-session-time">
                      {formatRelativeTime(s.ended_at || s.updated_at || s.created_at)}
                    </span>
                  </div>

                  <div className="wc-session-intent">
                    {s.detected_intent || 'General Inquiry'}
                  </div>

                  <div className="wc-session-preview">{previewText}</div>

                  <div className="wc-session-foot">
                    <span>{s.product_name || s.product_interest || 'Website'}</span>
                    <span>{msgCount} {msgCount === 1 ? 'msg' : 'msgs'}</span>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* Right Main Pane: Active Session Detail & Transcript */}
      <section className="wc-main" aria-label="Active chat transcript">
        <header className="wc-main-header">
          <div className="wc-visitor-identity">
            <div className="wc-visitor-avatar">{getInitials(visitorDisplayName)}</div>
            <div style={{ minWidth: 0 }}>
              <div className="wc-visitor-name">
                <span>{visitorDisplayName}</span>
                <span className="wc-source-tag">
                  <Bot size={11} />
                  <span>{activeSession.source || 'Website Chat'}</span>
                </span>
              </div>
              <div className="wc-visitor-meta">
                {activeSession.visitor_email && (
                  <a href={`mailto:${activeSession.visitor_email}`}>
                    <Mail size={12} /> {activeSession.visitor_email}
                  </a>
                )}
                {activeSession.visitor_phone && (
                  <a href={`tel:${activeSession.visitor_phone}`}>
                    <Phone size={12} /> {activeSession.visitor_phone}
                  </a>
                )}
                <span>
                  <Clock size={12} /> {formatDateTime(activeSession.started_at || activeSession.created_at)}
                </span>
              </div>
            </div>
          </div>

          <div className="wc-header-actions">
            <span className="wc-live-pill" title="Auto-refreshing every 3 seconds">
              <span className="wc-live-dot" />
              <span>Live</span>
            </span>
            {onRefresh && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleManualRefresh}
                disabled={refreshing}
                title="Refresh chat sessions now"
                style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}
              >
                <RefreshCw size={13} className={refreshing ? 'spinner' : ''} />
                <span>Refresh</span>
              </button>
            )}
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleCopyTranscript}
              style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}
            >
              {copiedTranscript ? <Check size={13} color="var(--success)" /> : <Copy size={13} />}
              <span>{copiedTranscript ? 'Copied' : 'Copy transcript'}</span>
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setBriefExpanded((prev) => !prev)}
              style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}
            >
              <Sparkles size={13} color="var(--accent-purple, #7c3aed)" />
              <span>AI brief</span>
              {briefExpanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
            </button>
          </div>
        </header>

        {briefExpanded && (
          <div className="wc-brief">
            <div className="wc-brief-head">
              <div className="wc-brief-summary">
                <Sparkles size={16} className="wc-brief-icon" />
                <span>
                  {activeSession.ai_summary || 'No AI summary was provided for this chat session.'}
                </span>
              </div>
            </div>

            <div className="wc-brief-chips">
              <span className="wc-meta-chip">
                <Tag size={12} />
                <span>Intent:</span>
                <strong>{activeSession.detected_intent || 'General Inquiry'}</strong>
              </span>

              <span className="wc-meta-chip">
                <Package size={12} />
                <span>Product:</span>
                <strong>
                  {activeSession.product_name
                    ? `${activeSession.product_name}${activeSession.product_code ? ` (${activeSession.product_code})` : ''}`
                    : (activeSession.product_interest || 'Not specified')}
                </strong>
              </span>

              {activeSession.page_url && (
                <span className="wc-meta-chip">
                  <Globe size={12} />
                  <a href={activeSession.page_url} target="_blank" rel="noopener noreferrer">
                    <span>{activeSession.page_url}</span>
                    <ExternalLink size={11} style={{ flexShrink: 0 }} />
                  </a>
                </span>
              )}

              <span className="wc-meta-chip">
                <Hash size={12} />
                <code>{activeSession.session_id}</code>
              </span>
            </div>
          </div>
        )}

        <div className="wc-transcript-bar">
          <span>
            Showing {visibleMessages.length} of {allMessages.length}{' '}
            {allMessages.length === 1 ? 'message' : 'messages'}
          </span>

          {allMessages.length > 0 && (
            <div className="wc-filter-group" role="group" aria-label="Filter transcript messages">
              <button
                type="button"
                className={`wc-filter-btn ${roleFilter === 'all' ? 'active' : ''}`}
                onClick={() => setRoleFilter('all')}
              >
                All messages
              </button>
              <button
                type="button"
                className={`wc-filter-btn ${roleFilter === 'visitor' ? 'active' : ''}`}
                onClick={() => setRoleFilter('visitor')}
              >
                Visitor only
              </button>
            </div>
          )}
        </div>

        <div className="wc-thread" ref={threadRef}>
          {visibleMessages.length === 0 ? (
            <div style={{ margin: 'auto', textAlign: 'center', color: 'var(--text-dim)', fontSize: '0.85rem' }}>
              {allMessages.length === 0
                ? 'No individual chat messages were included in this session.'
                : 'No visitor messages match the current filter.'}
            </div>
          ) : (
            <>
              <div className="wc-date-divider">
                Session started {formatDateTime(activeSession.started_at || activeSession.created_at)}
              </div>

              {visibleMessages.map((msg, idx) => {
                const isBot = msg.role === 'bot';
                return (
                  <div
                    key={`${activeSession.id}-msg-${idx}`}
                    className={`wc-msg-row ${isBot ? 'bot' : 'visitor'}`}
                  >
                    <div className="wc-msg-avatar" aria-hidden="true">
                      {isBot ? <Bot size={14} /> : <User size={14} />}
                    </div>
                    <div className="wc-msg-col">
                      <div className="wc-bubble">{msg.text}</div>
                      <div className="wc-msg-meta">
                        <span>{isBot ? (activeSession.source || 'AI Bot') : visitorDisplayName}</span>
                        {msg.timestamp && <span>• {formatDateTime(msg.timestamp)}</span>}
                      </div>
                    </div>
                  </div>
                );
              })}
            </>
          )}
        </div>
      </section>
    </div>
  );
};
