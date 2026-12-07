import React, { useState, useEffect } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import apiClient from '../api/client';
import { useAuth } from '../context/AuthContext';
import { formatCurrency } from '../utils/format';
import { useLanguage } from '../context/LanguageContext';

const getCategoryIcon = (category) => {
  switch (category?.toLowerCase()) {
    case 'food': return 'fa-utensils';
    case 'transport': return 'fa-car';
    case 'utilities': return 'fa-bolt';
    case 'shopping': return 'fa-bag-shopping';
    case 'entertainment': return 'fa-film';
    case 'subscriptions': return 'fa-repeat';
    case 'health': return 'fa-heart-pulse';
    case 'income': return 'fa-wallet';
    case 'transfer': return 'fa-arrow-right-arrow-left';
    default: return 'fa-receipt';
  }
};

function Chat() {
  const { user } = useAuth();
  const { t, getCategoryName, language } = useLanguage();
  const [activeTab, setActiveTab] = useState('transaction'); // 'transaction' or 'chat'

  // Ask AI states
  const [chatInput, setChatInput] = useState('');
  const [chatHistory, setChatHistory] = useState([
    { sender: 'bot', text: t('chat.welcome_chat') }
  ]);
  const [chatLoading, setChatLoading] = useState(false);

  // Add Transaction states
  const [txnInput, setTxnInput] = useState('');
  const [txnHistory, setTxnHistory] = useState([
    {
      sender: 'bot',
      text: t('chat.welcome_txn')
    }
  ]);
  const [txnLoading, setTxnLoading] = useState(false);

  // Load chat histories from localStorage on user change or mount
  useEffect(() => {
    if (user) {
      const savedChat = localStorage.getItem(`chat_history_${user.user_id}`);
      if (savedChat) {
        setChatHistory(JSON.parse(savedChat));
      } else {
        setChatHistory([
          { sender: 'bot', text: t('chat.welcome_chat') }
        ]);
      }

      const savedTxn = localStorage.getItem(`chat_txn_history_${user.user_id}`);
      if (savedTxn) {
        setTxnHistory(JSON.parse(savedTxn));
      } else {
        setTxnHistory([
          {
            sender: 'bot',
            text: t('chat.welcome_txn')
          }
        ]);
      }
    }
  }, [user]);

  // If chat/txn has only the initial welcome message, refresh it when language changes
  useEffect(() => {
    setChatHistory(prev => {
      if (prev.length === 1 && prev[0].sender === 'bot' && !prev[0].transaction) {
        return [{ sender: 'bot', text: t('chat.welcome_chat') }];
      }
      return prev;
    });
    setTxnHistory(prev => {
      if (prev.length === 1 && prev[0].sender === 'bot' && !prev[0].transaction) {
        return [{ sender: 'bot', text: t('chat.welcome_txn') }];
      }
      return prev;
    });
  }, [language]);

  // Save chat history to localStorage whenever it changes
  useEffect(() => {
    if (user) {
      localStorage.setItem(`chat_history_${user.user_id}`, JSON.stringify(chatHistory));
    }
  }, [chatHistory, user]);

  // Save txn history to localStorage whenever it changes
  useEffect(() => {
    if (user) {
      localStorage.setItem(`chat_txn_history_${user.user_id}`, JSON.stringify(txnHistory));
    }
  }, [txnHistory, user]);

  const sendMessage = async (overrideMsg = null) => {
    if (activeTab === 'chat') {
      const msg = (typeof overrideMsg === 'string' ? overrideMsg : chatInput).trim();
      if (!msg) return;
      setChatHistory(prev => [...prev, { sender: 'user', text: msg }]);
      if (typeof overrideMsg !== 'string') setChatInput('');
      setChatLoading(true);
      
      try {
        const historyPayload = [];
        for (const h of chatHistory) {
          if (h.status === 'error') {
            continue;
          }
          if (historyPayload.length === 0 && h.sender === 'bot') {
            continue;
          }
          historyPayload.push({
            role: h.sender === 'user' ? 'user' : 'assistant',
            content: h.text
          });
        }

        const res = await apiClient.post(
          '/chat',
          { message: msg, history: historyPayload },
          { timeout: 120000 }
        );
        setChatHistory(prev => [
          ...prev,
          {
            sender: 'bot',
            text: res.data.reply,
            evidence: res.data.evidence_transactions || [],
            metrics: res.data.metrics || null,
            verificationStatus: res.data.verification_status || null,
            faithfulnessScore: res.data.faithfulness_score ?? null,
          }
        ]);
      } catch (err) {
        console.error('Ask AI error:', err);
        const detail = err.response?.data?.detail || err.message;
        const errText = detail ? `${t('chat.error_connect')} (${detail})` : t('chat.error_connect');
        setChatHistory(prev => [...prev, { sender: 'bot', status: 'error', text: errText }]);
      } finally {
        setChatLoading(false);
      }
    } else {
      if (!txnInput.trim()) return;
      const msg = txnInput.trim();
      setTxnHistory(prev => [...prev, { sender: 'user', text: msg }]);
      setTxnInput('');
      setTxnLoading(true);
      
      try {
        const res = await apiClient.post('/chat/transaction', { message: msg });
        const st = res.data.status;
        if (st === 'saved' || st === 'updated' || st === 'deleted') {
          setTxnHistory(prev => [...prev, {
            sender: 'bot',
            text: res.data.message || '',
            status: st,
            transaction: res.data.transaction,
            previous: res.data.previous || null
          }]);
        } else if (st === 'ambiguous') {
          setTxnHistory(prev => [...prev, {
            sender: 'bot',
            text: res.data.detail || '',
            status: 'ambiguous',
            action: res.data.action,
            candidates: res.data.candidates || [],
            updates: res.data.updates || null
          }]);
        } else {
          setTxnHistory(prev => [...prev, {
            sender: 'bot',
            text: res.data.detail || t('chat.error_parse'),
            status: 'error'
          }]);
        }
      } catch (err) {
        console.error('Chat transaction error:', err);
        const detail = err.response?.data?.detail || err.message;
        const errText = detail ? `${t('chat.error_connect')} (${detail})` : t('chat.error_connect');
        setTxnHistory(prev => [...prev, { sender: 'bot', status: 'error', text: errText }]);
      } finally {
        setTxnLoading(false);
      }
    }
  };

  const handleResolveAmbiguous = async (msgIndex, candidate, action, updates) => {
    try {
      if (action === 'delete') {
        await apiClient.delete(`/transactions/${encodeURIComponent(candidate.id)}`);
        setTxnHistory(prev => prev.map((m, idx) =>
          idx === msgIndex
            ? { sender: 'bot', status: 'deleted', transaction: candidate, text: '' }
            : m
        ));
      } else if (action === 'edit' && updates) {
        const res = await apiClient.put(`/transactions/${encodeURIComponent(candidate.id)}`, updates);
        setTxnHistory(prev => prev.map((m, idx) =>
          idx === msgIndex
            ? { sender: 'bot', status: 'updated', transaction: res.data.transaction || { ...candidate, ...updates }, previous: candidate, text: '' }
            : m
        ));
      }
    } catch (err) {
      setTxnHistory(prev => [...prev, { sender: 'bot', text: t('chat.error_connect'), status: 'error' }]);
    }
  };

  const clearHistory = () => {
    const isChat = activeTab === 'chat';
    const confirmMessage = isChat
      ? t('chat.confirm_clear_chat')
      : t('chat.confirm_clear_txn');

    if (window.confirm(confirmMessage)) {
      if (isChat) {
        const initial = [
          { sender: 'bot', text: t('chat.welcome_chat') }
        ];
        setChatHistory(initial);
        if (user) {
          localStorage.removeItem(`chat_history_${user.user_id}`);
        }
      } else {
        const initial = [
          {
            sender: 'bot',
            text: t('chat.welcome_txn')
          }
        ];
        setTxnHistory(initial);
        if (user) {
          localStorage.removeItem(`chat_txn_history_${user.user_id}`);
        }
      }
    }
  };

  const currentHistory = activeTab === 'chat' ? chatHistory : txnHistory;
  const currentLoading = activeTab === 'chat' ? chatLoading : txnLoading;
  const currentInputValue = activeTab === 'chat' ? chatInput : txnInput;
  const setCurrentInput = activeTab === 'chat' ? setChatInput : setTxnInput;
  const placeholderText = activeTab === 'chat' 
    ? t('chat.chat_placeholder') 
    : t('chat.txn_placeholder');

  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 0, marginBottom: '1rem' }}>
        <h3 style={{ margin: 0 }}>
          <i className="fa-solid fa-robot" style={{ color: 'var(--primary)' }}></i> {t('chat.title')}
        </h3>
        <button 
          onClick={clearHistory} 
          title={t('chat.clear_tooltip')}
          style={{
            background: 'transparent',
            border: 'none',
            color: 'var(--text-muted)',
            cursor: 'pointer',
            padding: '0.5rem',
            borderRadius: '50%',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            transition: 'all 0.2s ease',
            fontSize: '1.1rem'
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.color = '#ef4444';
            e.currentTarget.style.background = 'rgba(239, 68, 68, 0.1)';
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.color = 'var(--text-muted)';
            e.currentTarget.style.background = 'transparent';
          }}
        >
          <i className="fa-solid fa-trash-can"></i>
        </button>
      </div>

      {/* Tabs navigation */}
      <div style={{
        display: 'flex',
        gap: '0.5rem',
        background: 'rgba(255, 255, 255, 0.3)',
        padding: '4px',
        borderRadius: '14px',
        marginBottom: '1.5rem',
        border: '1px solid rgba(255, 255, 255, 0.5)',
        width: 'fit-content'
      }}>
        <button
          onClick={() => setActiveTab('transaction')}
          style={{
            padding: '0.6rem 1.2rem',
            borderRadius: '10px',
            border: 'none',
            background: activeTab === 'transaction' ? 'linear-gradient(135deg, var(--primary) 0%, var(--primary-dark) 100%)' : 'transparent',
            color: activeTab === 'transaction' ? 'white' : 'var(--text-muted)',
            fontWeight: '600',
            cursor: 'pointer',
            transition: 'all 0.2s ease',
            boxShadow: activeTab === 'transaction' ? '0 4px 10px rgba(37,99,235,0.2)' : 'none'
          }}
        >
          <i className="fa-solid fa-receipt" style={{ marginRight: '8px' }}></i> {t('chat.tab_transaction')}
        </button>
        <button
          onClick={() => setActiveTab('chat')}
          style={{
            padding: '0.6rem 1.2rem',
            borderRadius: '10px',
            border: 'none',
            background: activeTab === 'chat' ? 'linear-gradient(135deg, var(--primary) 0%, var(--primary-dark) 100%)' : 'transparent',
            color: activeTab === 'chat' ? 'white' : 'var(--text-muted)',
            fontWeight: '600',
            cursor: 'pointer',
            transition: 'all 0.2s ease',
            boxShadow: activeTab === 'chat' ? '0 4px 10px rgba(37,99,235,0.2)' : 'none'
          }}
        >
          <i className="fa-solid fa-comments" style={{ marginRight: '8px' }}></i> {t('chat.tab_chat')}
        </button>
      </div>

      <p style={{color:'var(--text-muted)', fontSize:'0.9rem', marginBottom: '1.5rem'}}>
        {activeTab === 'chat' ? t('chat.chat_desc') : t('chat.txn_desc')}
      </p>
      
      <div className="chat-box" style={{
        display: 'flex',
        flexDirection: 'column',
        gap: '1rem',
        height: 'calc(100vh - 340px)',
        minHeight: '420px',
        overflowY: 'auto',
        padding: '1.5rem',
        background: 'rgba(255,255,255,0.4)',
        border: '1px solid rgba(255,255,255,0.8)',
        borderRadius: 'var(--radius)',
        marginBottom: '1rem',
        boxShadow: 'inset 0 4px 15px rgba(0,0,0,0.02)'
      }}>
        {currentHistory.map((msg, i) => (
          <div key={i} style={{
            padding: '1rem 1.25rem',
            borderRadius: '16px',
            maxWidth: '80%',
            lineHeight: 1.6,
            fontSize: '0.95rem',
            background: msg.sender === 'user' ? 'linear-gradient(135deg, var(--primary) 0%, var(--primary-dark) 100%)' : 'rgba(255, 255, 255, 0.8)',
            color: msg.sender === 'user' ? 'white' : 'var(--text-main)',
            alignSelf: msg.sender === 'user' ? 'flex-end' : 'flex-start',
            borderBottomRightRadius: msg.sender === 'user' ? '4px' : '16px',
            borderBottomLeftRadius: msg.sender === 'bot' ? '4px' : '16px',
            border: msg.sender === 'bot' ? '1px solid rgba(255,255,255,1)' : 'none',
            boxShadow: msg.sender === 'user' ? '0 4px 15px rgba(37,99,235,0.3)' : '0 4px 15px rgba(0,0,0,0.05)',
            backdropFilter: 'blur(10px)',
            display: 'flex',
            flexDirection: 'column',
            gap: '0.5rem'
          }}>
            {msg.sender === 'bot' && (
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', marginBottom: '0.15rem' }}>
                <span style={{
                  width: '22px',
                  height: '22px',
                  borderRadius: '7px',
                  background: 'rgba(37, 99, 235, 0.1)',
                  color: 'var(--primary)',
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: '0.72rem'
                }}>
                  <i className="fa-solid fa-robot"></i>
                </span>
                <strong style={{ color: 'var(--primary-dark)', fontSize: '0.85rem' }}>BudgetBot AI</strong>
              </div>
            )}
            {msg.sender === 'bot' ? (
              <>
                {msg.status === 'error' ? (
                  <div style={{ color: 'var(--error)', display: 'flex', alignItems: 'center', gap: '0.5rem', fontWeight: 500 }}>
                    <i className="fa-solid fa-circle-exclamation"></i>
                    <span>{msg.text}</span>
                  </div>
                ) : !( ['saved', 'updated', 'deleted', 'ambiguous'].includes(msg.status) ) && (
                  <>
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      components={{
                        h3: ({ children }) => <h4 style={{ margin: '0.2rem 0 0.5rem 0', fontSize: '0.98rem', fontWeight: 700, color: 'var(--primary-dark)' }}>{children}</h4>,
                        h4: ({ children }) => <h5 style={{ margin: '0.2rem 0 0.4rem 0', fontSize: '0.92rem', fontWeight: 700, color: 'var(--text-main)' }}>{children}</h5>,
                        p: ({ children }) => <p style={{ margin: '0.3rem 0' }}>{children}</p>,
                        ul: ({ children }) => <ul style={{ margin: '0.3rem 0 0.5rem 0', paddingLeft: '1.25rem' }}>{children}</ul>,
                        ol: ({ children }) => <ol style={{ margin: '0.3rem 0 0.5rem 0', paddingLeft: '1.25rem' }}>{children}</ol>,
                        li: ({ children }) => <li style={{ margin: '0.2rem 0' }}>{children}</li>,
                        strong: ({ children }) => <strong style={{ fontWeight: 700 }}>{children}</strong>,
                        code: ({ children }) => <code style={{ background: 'rgba(37,99,235,0.08)', color: 'var(--primary-dark)', padding: '0.1rem 0.4rem', borderRadius: '6px', fontWeight: 600, fontSize: '0.88em' }}>{children}</code>,
                        table: ({ children }) => (
                          <div style={{ overflowX: 'auto', margin: '0.5rem 0 0.25rem 0', borderRadius: '10px', border: '1px solid rgba(15, 23, 42, 0.08)', background: 'rgba(255,255,255,0.9)' }}>
                            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>{children}</table>
                          </div>
                        ),
                        thead: ({ children }) => <thead style={{ background: 'rgba(37, 99, 235, 0.07)' }}>{children}</thead>,
                        th: ({ children, style }) => <th style={{ ...style, padding: '0.55rem 0.75rem', fontWeight: 700, color: 'var(--text-muted)', fontSize: '0.78rem', textTransform: 'uppercase', letterSpacing: '0.3px', borderBottom: '1px solid rgba(15, 23, 42, 0.08)' }}>{children}</th>,
                        td: ({ children, style }) => <td style={{ ...style, padding: '0.5rem 0.75rem', borderBottom: '1px solid rgba(15, 23, 42, 0.05)' }}>{children}</td>,
                      }}
                    >
                      {msg.text}
                    </ReactMarkdown>

                    {(msg.verificationStatus || (msg.evidence && msg.evidence.length > 0)) && (() => {
                      const status = msg.verificationStatus || 'passed';
                      const badgeStyle = status === 'failed'
                        ? { bg: 'rgba(245, 158, 11, 0.14)', color: '#b45309', label: t('chat.fallback_badge'), icon: 'fa-database' }
                        : status === 'corrected'
                        ? { bg: 'rgba(37, 99, 235, 0.12)', color: 'var(--primary-dark)', label: t('chat.corrected_badge'), icon: 'fa-shield-halved' }
                        : { bg: 'rgba(16, 185, 129, 0.12)', color: '#047857', label: t('chat.verified_badge'), icon: 'fa-circle-check' };
                      const scorePct = msg.faithfulnessScore !== null && msg.faithfulnessScore !== undefined
                        ? Math.round(msg.faithfulnessScore * 100)
                        : null;

                      return (
                        <div style={{ marginTop: '0.45rem', paddingTop: '0.45rem', borderTop: '1px dashed rgba(15, 23, 42, 0.1)', display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                          {msg.verificationStatus && (
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                              <span style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '0.35rem',
                                background: badgeStyle.bg,
                                color: badgeStyle.color,
                                padding: '2px 9px',
                                borderRadius: '999px',
                                fontSize: '0.73rem',
                                fontWeight: 700
                              }}>
                                <i className={`fa-solid ${badgeStyle.icon}`}></i>
                                {badgeStyle.label}
                                {scorePct !== null && ` • ${t('chat.faithfulness')}: ${scorePct}%`}
                              </span>
                            </div>
                          )}

                          {msg.evidence && msg.evidence.length > 0 && (
                            <details style={{
                              background: 'rgba(255, 255, 255, 0.72)',
                              border: '1px solid rgba(15, 23, 42, 0.08)',
                              borderRadius: '10px',
                              padding: '0.45rem 0.65rem',
                              fontSize: '0.8rem'
                            }}>
                              <summary style={{ cursor: 'pointer', fontWeight: 700, color: 'var(--primary-dark)', userSelect: 'none' }}>
                                <i className="fa-solid fa-table-list" style={{ marginRight: '6px' }}></i>
                                {t('chat.sources_title', { count: msg.evidence.length })}
                              </summary>
                              <div style={{ overflowX: 'auto', marginTop: '0.5rem' }}>
                                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem' }}>
                                  <thead>
                                    <tr style={{ background: 'rgba(37, 99, 235, 0.06)', textAlign: 'left' }}>
                                      <th style={{ padding: '0.35rem 0.5rem', color: 'var(--text-muted)' }}>{t('chat.col_date')}</th>
                                      <th style={{ padding: '0.35rem 0.5rem', color: 'var(--text-muted)' }}>{t('chat.col_desc')}</th>
                                      <th style={{ padding: '0.35rem 0.5rem', color: 'var(--text-muted)' }}>{t('chat.col_cat')}</th>
                                      <th style={{ padding: '0.35rem 0.5rem', color: 'var(--text-muted)', textAlign: 'right' }}>{t('chat.col_amt')}</th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {msg.evidence.map((ev, idx) => (
                                      <tr key={ev.id || idx} style={{ borderTop: '1px solid rgba(15, 23, 42, 0.05)' }}>
                                        <td style={{ padding: '0.35rem 0.5rem', whiteSpace: 'nowrap' }}>{ev.date}</td>
                                        <td style={{ padding: '0.35rem 0.5rem' }}>{ev.description}</td>
                                        <td style={{ padding: '0.35rem 0.5rem', whiteSpace: 'nowrap' }}>
                                          <span style={{
                                            background: 'var(--primary-light)',
                                            color: 'var(--primary-dark)',
                                            padding: '1px 7px',
                                            borderRadius: '10px',
                                            fontSize: '0.72rem',
                                            fontWeight: 600
                                          }}>
                                            {getCategoryName(ev.category)}
                                          </span>
                                        </td>
                                        <td style={{
                                          padding: '0.35rem 0.5rem',
                                          textAlign: 'right',
                                          fontWeight: 700,
                                          whiteSpace: 'nowrap',
                                          color: ev.amount >= 0 ? 'var(--success)' : 'var(--error)'
                                        }}>
                                          {ev.amount >= 0 ? '+' : '-'}{formatCurrency(Math.abs(ev.amount))}
                                        </td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            </details>
                          )}
                        </div>
                      );
                    })()}
                  </>
                )}

                {['saved', 'updated', 'deleted'].includes(msg.status) && msg.transaction && (() => {
                  const isDeleted = msg.status === 'deleted';
                  const isUpdated = msg.status === 'updated';
                  const accentColor = isDeleted ? '#dc2626' : isUpdated ? '#2563eb' : '#059669';
                  const accentGrad = isDeleted
                    ? 'linear-gradient(90deg, #ef4444 0%, #dc2626 100%)'
                    : isUpdated
                    ? 'linear-gradient(90deg, #3b82f6 0%, #2563eb 100%)'
                    : 'linear-gradient(90deg, #10b981 0%, #059669 100%)';
                  const headerIcon = isDeleted ? 'fa-trash-can' : isUpdated ? 'fa-pen-to-square' : 'fa-circle-check';
                  const headerTitle = isDeleted
                    ? t('chat.card_deleted')
                    : isUpdated
                    ? t('chat.card_updated')
                    : t('chat.card_saved');

                  const conf = (msg.transaction.confidence || 'high').toLowerCase();
                  const confStyle = conf === 'high'
                    ? { bg: 'rgba(16, 185, 129, 0.12)', color: '#059669', label: t('chat.high_conf') }
                    : conf === 'medium'
                    ? { bg: 'rgba(245, 158, 11, 0.14)', color: '#d97706', label: t('chat.med_conf') }
                    : { bg: 'rgba(239, 68, 68, 0.12)', color: '#dc2626', label: t('chat.low_conf') };
                  return (
                    <div style={{
                      marginTop: '0.2rem',
                      background: 'rgba(255, 255, 255, 0.96)',
                      border: `1px solid ${isDeleted ? 'rgba(239, 68, 68, 0.25)' : isUpdated ? 'rgba(37, 99, 235, 0.25)' : 'rgba(16, 185, 129, 0.22)'}`,
                      borderRadius: '14px',
                      padding: '0.95rem 1.1rem',
                      boxShadow: '0 4px 14px rgba(0,0,0,0.04)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '0.45rem',
                      minWidth: '300px',
                      color: 'var(--text-main)',
                      position: 'relative',
                      overflow: 'hidden'
                    }}>
                      <div style={{
                        position: 'absolute',
                        top: 0,
                        left: 0,
                        right: 0,
                        height: '4px',
                        background: accentGrad
                      }} />

                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', fontWeight: 'bold', fontSize: '0.88rem' }}>
                        <span style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', color: accentColor }}>
                          <i className={`fa-solid ${headerIcon}`}></i> {headerTitle}
                        </span>
                        {!isDeleted && (
                          <span style={{
                            background: confStyle.bg,
                            color: confStyle.color,
                            padding: '2px 9px',
                            borderRadius: '12px',
                            fontSize: '0.72rem',
                            fontWeight: 700
                          }}>
                            {confStyle.label}
                          </span>
                        )}
                      </div>

                      <hr style={{ border: 'none', borderTop: '1px dashed rgba(0,0,0,0.1)', margin: '0.25rem 0' }} />

                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem', fontSize: '0.86rem' }}>
                        <span style={{ color: 'var(--text-muted)' }}>{t('chat.card_desc')}</span>
                        <strong style={{ textAlign: 'right', textDecoration: isDeleted ? 'line-through' : 'none' }}>
                          {isUpdated && msg.previous && msg.previous.description !== msg.transaction.description
                            ? <><span style={{ textDecoration: 'line-through', color: 'var(--text-muted)', fontWeight: 500, marginRight: '6px' }}>{msg.previous.description}</span>→ {msg.transaction.description}</>
                            : msg.transaction.description}
                        </strong>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem', fontSize: '0.86rem' }}>
                        <span style={{ color: 'var(--text-muted)' }}>{t('chat.card_date')}</span>
                        <strong>
                          {isUpdated && msg.previous && msg.previous.date !== msg.transaction.date
                            ? <><span style={{ textDecoration: 'line-through', color: 'var(--text-muted)', fontWeight: 500, marginRight: '6px' }}>{msg.previous.date}</span>→ {msg.transaction.date}</>
                            : msg.transaction.date}
                        </strong>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem', fontSize: '0.86rem', alignItems: 'center' }}>
                        <span style={{ color: 'var(--text-muted)' }}>{t('chat.card_cat')}</span>
                        <span style={{
                          background: 'var(--primary-light)',
                          color: 'var(--primary-dark)',
                          padding: '2px 9px',
                          borderRadius: '12px',
                          fontSize: '0.76rem',
                          fontWeight: 600,
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: '0.3rem'
                        }}>
                          <i className={`fa-solid ${getCategoryIcon(msg.transaction.category)}`}></i> {getCategoryName(msg.transaction.category)}
                        </span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem', fontSize: '0.94rem', marginTop: '0.2rem', paddingTop: '0.35rem', borderTop: '1px solid rgba(0,0,0,0.05)' }}>
                        <span style={{ color: 'var(--text-muted)', fontWeight: 600 }}>{t('chat.card_amt')}</span>
                        <strong style={{ color: isDeleted ? '#94a3b8' : msg.transaction.amount >= 0 ? 'var(--success)' : 'var(--error)', fontSize: '1.02rem', textDecoration: isDeleted ? 'line-through' : 'none' }}>
                          {msg.transaction.amount >= 0 ? '+' : '-'}{formatCurrency(Math.abs(msg.transaction.amount))}
                        </strong>
                      </div>
                    </div>
                  );
                })()}

                {msg.status === 'ambiguous' && msg.candidates && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', minWidth: '320px' }}>
                    <div style={{ fontWeight: 600, fontSize: '0.88rem', color: 'var(--warn)' }}>
                      <i className="fa-solid fa-circle-question" style={{ marginRight: '6px' }}></i>
                      {msg.text}
                    </div>
                    {msg.candidates.map((cand) => (
                      <div
                        key={cand.id}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: '0.75rem',
                          padding: '0.55rem 0.75rem',
                          borderRadius: '10px',
                          background: '#ffffff',
                          border: '1px solid rgba(15, 23, 42, 0.08)',
                          fontSize: '0.84rem'
                        }}
                      >
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontWeight: 700, color: 'var(--text-main)' }}>{cand.description}</div>
                          <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                            {cand.date} • {getCategoryName(cand.category)} • {cand.amount >= 0 ? '+' : '-'}{formatCurrency(Math.abs(cand.amount))}
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleResolveAmbiguous(i, cand, msg.action, msg.updates)}
                          style={{
                            padding: '0.32rem 0.75rem',
                            borderRadius: '8px',
                            border: 'none',
                            background: msg.action === 'delete' ? '#fee2e2' : 'rgba(37, 99, 235, 0.12)',
                            color: msg.action === 'delete' ? '#dc2626' : 'var(--primary)',
                            fontWeight: 700,
                            fontSize: '0.78rem',
                            cursor: 'pointer',
                            whiteSpace: 'nowrap'
                          }}
                        >
                          {msg.action === 'delete' ? (language === 'vi' ? 'Xóa' : 'Delete') : (language === 'vi' ? 'Cập nhật' : 'Update')}
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <div>{msg.text}</div>
            )}
          </div>
        ))}
        {currentLoading && (
          <div style={{alignSelf: 'flex-start', color: 'var(--text-muted)', background: 'rgba(255,255,255,0.8)', padding: '0.75rem 1rem', borderRadius: '16px', borderBottomLeftRadius: '4px', border: '1px solid white', boxShadow: '0 4px 15px rgba(0,0,0,0.05)'}}>
            <span className="spinner"></span> {t('chat.analyzing')}
          </div>
        )}
      </div>

      {activeTab === 'chat' && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem', marginBottom: '0.75rem' }}>
          {[t('chat.quick_q1'), t('chat.quick_q2'), t('chat.quick_q3'), t('chat.quick_q4')].map((q) => (
            <button
              key={q}
              type="button"
              disabled={currentLoading}
              onClick={() => sendMessage(q)}
              style={{
                padding: '0.35rem 0.75rem',
                borderRadius: '999px',
                border: '1px solid rgba(37, 99, 235, 0.22)',
                background: 'rgba(255, 255, 255, 0.75)',
                color: 'var(--primary-dark)',
                fontSize: '0.8rem',
                fontWeight: 600,
                cursor: 'pointer',
                transition: 'all 0.15s ease'
              }}
            >
              <i className="fa-solid fa-sparkles" style={{ marginRight: '5px', fontSize: '0.72rem', color: 'var(--primary)' }}></i>
              {q}
            </button>
          ))}
        </div>
      )}
      
      <div className="chat-input" style={{display: 'flex', gap: '0.5rem'}}>
        <input 
            type="text" 
          value={currentInputValue}
          onChange={(e) => setCurrentInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && sendMessage()}
          placeholder={placeholderText} 
          style={{flex: 1}}
          disabled={currentLoading}
        />
        <button className="btn-primary" onClick={() => sendMessage()} disabled={currentLoading}>
          <i className="fa-solid fa-paper-plane"></i>
        </button>
      </div>
    </div>
  );
}

export default Chat;
