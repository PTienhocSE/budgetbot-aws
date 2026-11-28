import React, { useState, useEffect, useCallback } from 'react';
import apiClient from '../api/client';
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend } from 'recharts';
import { formatCurrency, formatShortVND } from '../utils/format';
import { useLanguage } from '../context/LanguageContext';
import { useAuth } from '../context/AuthContext';
import GlassSelect from '../components/GlassSelect';
import './Coach.css';

const CATEGORY_OPTIONS = [
  'Food',
  'Transport',
  'Shopping',
  'Utilities',
  'Entertainment',
  'Health',
  'Subscriptions',
  'Other',
];

const GOAL_PRESETS = [
  { label: '5M', value: 5000000 },
  { label: '10M', value: 10000000 },
  { label: '20M', value: 20000000 },
  { label: '50M', value: 50000000 },
];

const SIM_PRESETS = [
  { label: '500k', value: 500000 },
  { label: '1.5M', value: 1500000 },
  { label: '3M', value: 3000000 },
  { label: '10M', value: 10000000 },
];

const COLORS = ['#3b82f6', '#8b5cf6', '#ec4899', '#f59e0b', '#10b981', '#06b6d4', '#f43f5e'];

function Coach() {
  const { user } = useAuth();
  const { t, getCategoryName, language } = useLanguage();

  // Section 1: Forecast, Cap Risks, Leaks & Anomalies
  const [forecast, setForecast] = useState(null);
  const [forecastLoading, setForecastLoading] = useState(true);
  const [forecastError, setForecastError] = useState('');
  const [quickCapping, setQuickCapping] = useState(null);

  // Section 2: Interactive Planner (Goal Planner & Purchase Simulator)
  const [plannerTab, setPlannerTab] = useState('goal'); // 'goal' | 'simulator'

  // Goal Planner states
  const [goalName, setGoalName] = useState('');
  const [goalAmount, setGoalAmount] = useState('');
  const [goalMonths, setGoalMonths] = useState('6');
  const [goalPlan, setGoalPlan] = useState(null);
  const [goalLoading, setGoalLoading] = useState(false);
  const [savedGoals, setSavedGoals] = useState([]);
  const [goalSaving, setGoalSaving] = useState(false);
  const [applyingCutCat, setApplyingCutCat] = useState(null);
  const [appliedCapsMap, setAppliedCapsMap] = useState({});

  // Purchase Simulator states
  const [simName, setSimName] = useState('');
  const [simAmount, setSimAmount] = useState('');
  const [simCategory, setSimCategory] = useState('Shopping');
  const [simInstallments, setSimInstallments] = useState('1');
  const [simResult, setSimResult] = useState(null);
  const [simLoading, setSimLoading] = useState(false);

  // Section 3: AI Coach Deep Insights
  const [insights, setInsights] = useState(null);
  const [suggestedCaps, setSuggestedCaps] = useState([]);
  const [chartData, setChartData] = useState(null);
  const [generatedAt, setGeneratedAt] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [handlingCap, setHandlingCap] = useState(null);

  const loadForecastAndGoals = useCallback(async () => {
    setForecastLoading(true);
    setForecastError('');
    try {
      const [fcRes, goalsRes] = await Promise.all([
        apiClient.get('/coach/forecast'),
        apiClient.get('/coach/goals'),
      ]);
      setForecast(fcRes.data);
      setSavedGoals(goalsRes.data?.goals || []);
    } catch (err) {
      setForecastError(t('coach.fail_forecast') + (err.response?.data?.detail || err.message));
    }
    setForecastLoading(false);
  }, [t]);

  useEffect(() => {
    loadForecastAndGoals();
  }, [loadForecastAndGoals]);

  // Restore cached AI report per user
  useEffect(() => {
    if (!user?.user_id) return;
    try {
      const cached = localStorage.getItem(`coach_report_${user.user_id}`);
      if (cached) {
        const parsed = JSON.parse(cached);
        setInsights(parsed.insights || null);
        setSuggestedCaps(parsed.suggested_caps || []);
        setChartData(parsed.chartData || null);
        setGeneratedAt(parsed.generated_at || null);
      }
    } catch {
      // Ignore malformed cache
    }
  }, [user]);

  const handleQuickApplyCap = async (category, amount) => {
    setQuickCapping(category);
    try {
      await apiClient.post('/caps', { category, amount });
      await loadForecastAndGoals();
    } catch (err) {
      window.alert(t('coach.fail_cap') + (err.response?.data?.detail || err.message));
    }
    setQuickCapping(null);
  };

  const handleCalculateGoal = async (e) => {
    e?.preventDefault?.();
    const numAmt = Number(goalAmount);
    const numMonths = parseInt(goalMonths, 10);
    if (!goalName.trim() || !numAmt || numAmt <= 0 || !numMonths || numMonths < 1) return;

    setGoalLoading(true);
    try {
      const res = await apiClient.post('/coach/goal-plan', {
        name: goalName.trim(),
        target_amount: numAmt,
        target_months: numMonths,
      });
      setGoalPlan(res.data);
      setAppliedCapsMap({});
    } catch (err) {
      window.alert(err.response?.data?.detail || err.message);
    }
    setGoalLoading(false);
  };

  const handleSaveGoal = async () => {
    const numAmt = Number(goalAmount);
    const numMonths = parseInt(goalMonths, 10);
    if (!goalName.trim() || !numAmt || numAmt <= 0 || !numMonths || numMonths < 1) return;

    setGoalSaving(true);
    try {
      await apiClient.post('/coach/goals', {
        name: goalName.trim(),
        target_amount: numAmt,
        target_months: numMonths,
      });
      await loadForecastAndGoals();
    } catch (err) {
      window.alert(err.response?.data?.detail || err.message);
    }
    setGoalSaving(false);
  };

  const handleDeleteGoal = async (goalId) => {
    try {
      await apiClient.delete(`/coach/goals/${encodeURIComponent(goalId)}`);
      setSavedGoals((prev) => prev.filter((g) => g.id !== goalId));
    } catch (err) {
      window.alert(err.response?.data?.detail || err.message);
    }
  };

  const handleInspectSavedGoal = async (goal) => {
    setGoalName(goal.name);
    setGoalAmount(String(goal.target_amount));
    setGoalMonths(String(goal.target_months));
    setGoalLoading(true);
    try {
      const res = await apiClient.post('/coach/goal-plan', {
        name: goal.name,
        target_amount: goal.target_amount,
        target_months: goal.target_months,
      });
      setGoalPlan(res.data);
      setAppliedCapsMap({});
    } catch (err) {
      window.alert(err.response?.data?.detail || err.message);
    }
    setGoalLoading(false);
  };

  const handleApplyCutCap = async (cut) => {
    setApplyingCutCat(cut.category);
    try {
      await apiClient.post('/caps', { category: cut.category, amount: cut.suggested_cap });
      setAppliedCapsMap((prev) => ({ ...prev, [cut.category]: true }));
      await loadForecastAndGoals();
    } catch (err) {
      window.alert(t('coach.fail_cap') + (err.response?.data?.detail || err.message));
    }
    setApplyingCutCat(null);
  };

  const handleSimulatePurchase = async (e) => {
    e.preventDefault();
    const numAmt = Number(simAmount);
    const inst = parseInt(simInstallments, 10) || 1;
    if (!simName.trim() || !numAmt || numAmt <= 0) return;

    setSimLoading(true);
    try {
      const res = await apiClient.post('/coach/simulate-purchase', {
        item_name: simName.trim(),
        amount: numAmt,
        category: simCategory,
        installments: inst,
      });
      setSimResult(res.data);
    } catch (err) {
      window.alert(err.response?.data?.detail || err.message);
    }
    setSimLoading(false);
  };

  const generateInsights = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await apiClient.get('/coach');
      if (res.data.insights) {
        setInsights(res.data.insights);
        setSuggestedCaps(res.data.suggested_caps || []);
        setChartData(res.data.chartData);
        setGeneratedAt(res.data.generated_at || new Date().toISOString());
        if (user?.user_id) {
          localStorage.setItem(`coach_report_${user.user_id}`, JSON.stringify(res.data));
        }
      } else {
        setError(t('coach.no_insights'));
      }
    } catch (err) {
      setError(t('coach.fail_insights') + err.message);
    }
    setLoading(false);
  };

  const acceptCap = async (cap) => {
    setHandlingCap(cap.category);
    try {
      await apiClient.post('/caps', { category: cap.category, amount: cap.suggested_cap });
      setSuggestedCaps((prev) => prev.filter((c) => c.category !== cap.category));
      await loadForecastAndGoals();
    } catch (err) {
      window.alert(t('coach.fail_cap') + err.message);
    }
    setHandlingCap(null);
  };

  const ignoreCap = (category) => {
    setSuggestedCaps((prev) => prev.filter((c) => c.category !== category));
  };

  const getIcon = (type) => {
    if (type === 'positive') return <i className="fa-solid fa-piggy-bank"></i>;
    if (type === 'warning') return <i className="fa-solid fa-triangle-exclamation"></i>;
    return <i className="fa-solid fa-lightbulb"></i>;
  };

  const getStyle = (type) => {
    if (type === 'positive') return { bg: 'rgba(34, 197, 94, 0.06)', border: '#22c55e', text: '#14532d', desc: '#166534' };
    if (type === 'warning') return { bg: 'rgba(239, 68, 68, 0.06)', border: '#ef4444', text: '#7f1d1d', desc: '#991b1b' };
    return { bg: 'rgba(59, 130, 246, 0.06)', border: '#3b82f6', text: '#1e3a8a', desc: '#1e40af' };
  };

  const getStatusColor = (status) => {
    if (status === 'exceeded') return '#dc2626';
    if (status === 'at_risk' || status === 'warning') return '#f59e0b';
    return '#10b981';
  };

  const categorySelectOptions = CATEGORY_OPTIONS.map((cat) => ({
    value: cat,
    label: getCategoryName(cat),
  }));

  const installmentOptions = [
    { value: '1', label: language === 'vi' ? 'Trả 1 lần' : 'One-time' },
    { value: '3', label: language === 'vi' ? 'Trả góp 3 tháng' : '3 months' },
    { value: '6', label: language === 'vi' ? 'Trả góp 6 tháng' : '6 months' },
    { value: '12', label: language === 'vi' ? 'Trả góp 12 tháng' : '12 months' },
  ];

  return (
    <div className="coach-container">
      {/* ==================== SECTION 1: FORECAST & SPENDING LEAKS ==================== */}
      <section className="coach-section-card">
        <div className="coach-section-header">
          <div>
            <h2 className="coach-section-title">
              <i className="fa-solid fa-chart-line" style={{ color: 'var(--primary)' }}></i>
              {t('coach.forecast_title')}
            </h2>
            <p className="coach-section-subtitle">
              {forecast
                ? t('coach.forecast_subtitle_month')
                    .replace('{month}', forecast.month)
                    .replace('{elapsed}', forecast.days_elapsed)
                    .replace('{total}', forecast.days_in_month)
                : t('coach.forecast_subtitle')}
            </p>
          </div>
          <button
            type="button"
            className="btn-outline coach-btn-sm"
            onClick={loadForecastAndGoals}
            disabled={forecastLoading}
          >
            <i className={`fa-solid fa-rotate ${forecastLoading ? 'fa-spin' : ''}`} style={{ marginRight: '6px' }}></i>
            {t('coach.refresh')}
          </button>
        </div>

        {forecastError && (
          <div style={{ color: 'var(--error)', marginBottom: '1rem', fontSize: '0.9rem' }}>{forecastError}</div>
        )}

        {forecastLoading && !forecast ? (
          <div className="coach-empty">
            <span className="spinner" style={{ marginRight: '8px' }}></span>
            {t('coach.loading_forecast')}
          </div>
        ) : forecast && (
          <>
            {forecast.is_early_month && (
              <div className="coach-notice-bar">
                <i className="fa-solid fa-circle-info"></i>
                <span>{t('coach.early_month_note')}</span>
              </div>
            )}

            {/* 4 KPI Forecast Cards */}
            <div className="coach-kpi-grid">
              <div className="coach-kpi-pill">
                <span className="coach-kpi-label">{t('coach.kpi_burn_rate')}</span>
                <span className="coach-kpi-value">{formatCurrency(forecast.daily_burn_rate)}/{t('coach.day_short')}</span>
                <span className="coach-kpi-meta">
                  {t('coach.kpi_spent_so_far')}: {formatShortVND(forecast.current_expense)}
                </span>
              </div>

              <div className="coach-kpi-pill">
                <span className="coach-kpi-label">{t('coach.kpi_projected_expense')}</span>
                <span className="coach-kpi-value" style={{ color: '#dc2626' }}>
                  {formatCurrency(forecast.projected_expense)}
                </span>
                <span className="coach-kpi-meta">
                  {forecast.mom_change_pct !== null
                    ? `${forecast.mom_change_pct > 0 ? '+' : ''}${forecast.mom_change_pct}% ${t('coach.vs_last_month')}`
                    : `${t('coach.prev_month')}: ${formatShortVND(forecast.prev_month_expense)}`}
                </span>
              </div>

              <div className="coach-kpi-pill">
                <span className="coach-kpi-label">{t('coach.kpi_projected_net')}</span>
                <span
                  className="coach-kpi-value"
                  style={{ color: forecast.projected_net >= 0 ? '#059669' : '#dc2626' }}
                >
                  {forecast.projected_net >= 0 ? '+' : ''}{formatCurrency(forecast.projected_net)}
                </span>
                <span className="coach-kpi-meta">
                  {t('coach.income_month')}: {formatShortVND(forecast.current_income)}
                </span>
              </div>

              <div className="coach-kpi-pill">
                <span className="coach-kpi-label">{t('coach.kpi_baseline_surplus')}</span>
                <span
                  className="coach-kpi-value"
                  style={{ color: forecast.baseline?.avg_net >= 0 ? 'var(--primary)' : '#dc2626' }}
                >
                  {forecast.baseline?.avg_net >= 0 ? '+' : ''}{formatCurrency(forecast.baseline?.avg_net || 0)}
                </span>
                <span className="coach-kpi-meta">
                  {t('coach.days_remaining').replace('{days}', forecast.days_remaining)}
                </span>
              </div>
            </div>

            {/* Cap Forecast Table */}
            <div className="coach-subpanel" style={{ marginBottom: '1.25rem' }}>
              <h4 className="coach-subpanel-title">
                <i className="fa-solid fa-shield-halved" style={{ color: 'var(--primary)' }}></i>
                {t('coach.cap_forecast_title')}
              </h4>

              {forecast.cap_forecasts?.length > 0 ? (
                <div className="coach-cap-list">
                  {forecast.cap_forecasts.map((item) => {
                    const color = getStatusColor(item.status);
                    const actualWidth = Math.min(100, item.pct);
                    const projWidth = Math.min(100, item.projected_pct);
                    return (
                      <div key={item.category} className="coach-cap-item">
                        <div className="coach-cap-top">
                          <span className="coach-cap-cat">{getCategoryName(item.category)}</span>
                          <span className={`coach-badge ${item.status}`}>
                            {t(`coach.status_${item.status}`)}
                          </span>
                        </div>
                        <div className="coach-cap-nums">
                          <span>
                            {t('coach.spent_label')}: <strong>{formatCurrency(item.spent)}</strong> ({item.pct}%)
                            {' · '}
                            {t('coach.projected_label')}: <strong>{formatCurrency(item.projected_spend)}</strong>
                          </span>
                          <span>
                            {t('coach.cap_label')}: <strong>{formatCurrency(item.cap)}</strong>
                            {forecast.is_current_month && forecast.days_remaining > 0 && item.remaining > 0 && (
                              <> · {t('coach.safe_daily')}: <strong>{formatCurrency(item.safe_daily_allowance)}/{t('coach.day_short')}</strong></>
                            )}
                          </span>
                        </div>
                        <div className="coach-progress-track">
                          <div
                            className="coach-progress-projected"
                            style={{ width: `${projWidth}%`, background: color }}
                          />
                          <div
                            className="coach-progress-actual"
                            style={{ width: `${actualWidth}%`, background: color }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="coach-empty">{t('coach.no_caps_yet')}</div>
              )}

              {forecast.uncapped_top_categories?.length > 0 && (
                <div style={{ marginTop: '1rem', paddingTop: '0.85rem', borderTop: '1px dashed rgba(0,0,0,0.08)' }}>
                  <div style={{ fontSize: '0.82rem', fontWeight: 700, color: 'var(--text-muted)', marginBottom: '0.5rem' }}>
                    {t('coach.uncapped_suggest')}
                  </div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                    {forecast.uncapped_top_categories.map((u) => (
                      <button
                        key={u.category}
                        type="button"
                        className="coach-preset-pill"
                        disabled={quickCapping === u.category}
                        onClick={() => handleQuickApplyCap(u.category, u.suggested_cap)}
                      >
                        <i className="fa-solid fa-plus" style={{ marginRight: '5px', color: 'var(--primary)' }}></i>
                        {getCategoryName(u.category)}: {formatShortVND(u.suggested_cap)}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Leaks & Anomalies 2-column grid */}
            <div className="coach-two-col">
              <div className="coach-subpanel">
                <h4 className="coach-subpanel-title">
                  <i className="fa-solid fa-droplet" style={{ color: '#f59e0b' }}></i>
                  {t('coach.leaks_title')}
                </h4>
                {forecast.recurring_leaks?.length > 0 ? (
                  <div className="coach-item-list">
                    {forecast.recurring_leaks.map((leak, idx) => (
                      <div key={idx} className="coach-list-row">
                        <div className="coach-list-main">
                          <div className="coach-list-title">{leak.pattern}</div>
                          <div className="coach-list-sub">
                            {getCategoryName(leak.category)} · {leak.count} {t('coach.times_month')} · ~{formatShortVND(leak.annualized_impact)}/{t('coach.year_short')}
                          </div>
                        </div>
                        <div className="coach-list-amount">{formatCurrency(leak.total_amount)}</div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="coach-empty">{t('coach.no_leaks')}</div>
                )}
              </div>

              <div className="coach-subpanel">
                <h4 className="coach-subpanel-title">
                  <i className="fa-solid fa-bolt" style={{ color: '#ef4444' }}></i>
                  {t('coach.anomalies_title')}
                </h4>
                {forecast.anomalies?.length > 0 ? (
                  <div className="coach-item-list">
                    {forecast.anomalies.map((anom, idx) => (
                      <div key={anom.id || idx} className="coach-list-row">
                        <div className="coach-list-main">
                          <div className="coach-list-title">{anom.description}</div>
                          <div className="coach-list-sub">
                            {anom.date} · {getCategoryName(anom.category)} · {anom.multiplier}x {t('coach.avg_label')} ({formatShortVND(anom.category_avg)})
                          </div>
                        </div>
                        <div className="coach-list-amount">{formatCurrency(anom.amount)}</div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="coach-empty">{t('coach.no_anomalies')}</div>
                )}
              </div>
            </div>
          </>
        )}
      </section>

      {/* ==================== SECTION 2: GOAL PLANNER & WHAT-IF SIMULATOR ==================== */}
      <section className="coach-section-card">
        <div className="coach-section-header">
          <div>
            <h2 className="coach-section-title">
              <i className="fa-solid fa-compass" style={{ color: 'var(--primary)' }}></i>
              {t('coach.planner_title')}
            </h2>
            <p className="coach-section-subtitle">{t('coach.planner_subtitle')}</p>
          </div>

          <div className="coach-tabs">
            <button
              type="button"
              className={`coach-tab-btn ${plannerTab === 'goal' ? 'active' : ''}`}
              onClick={() => setPlannerTab('goal')}
            >
              <i className="fa-solid fa-bullseye"></i>
              {t('coach.tab_goals')}
            </button>
            <button
              type="button"
              className={`coach-tab-btn ${plannerTab === 'simulator' ? 'active' : ''}`}
              onClick={() => setPlannerTab('simulator')}
            >
              <i className="fa-solid fa-scale-balanced"></i>
              {t('coach.tab_simulator')}
            </button>
          </div>
        </div>

        {plannerTab === 'goal' ? (
          <div className="coach-two-col">
            <div className="coach-subpanel">
              <h4 className="coach-subpanel-title">
                <i className="fa-solid fa-piggy-bank" style={{ color: 'var(--primary)' }}></i>
                {t('coach.goal_form_title')}
              </h4>
              <form onSubmit={handleCalculateGoal}>
                <div className="coach-form-grid">
                  <div className="coach-field">
                    <label>{t('coach.goal_name')}</label>
                    <input
                      type="text"
                      value={goalName}
                      onChange={(e) => setGoalName(e.target.value)}
                      placeholder={t('coach.goal_name_ph')}
                      required
                    />
                  </div>
                  <div className="coach-field">
                    <label>{t('coach.goal_amount')}</label>
                    <input
                      type="number"
                      min="0"
                      step="any"
                      value={goalAmount}
                      onChange={(e) => setGoalAmount(e.target.value)}
                      placeholder="20000000"
                      required
                    />
                    <span className="coach-preview-hint">
                      {Number(goalAmount) > 0 ? `≈ ${formatCurrency(Number(goalAmount))}` : ''}
                    </span>
                  </div>
                  <div className="coach-field">
                    <label>{t('coach.goal_months')}</label>
                    <input
                      type="number"
                      min="1"
                      max="120"
                      value={goalMonths}
                      onChange={(e) => setGoalMonths(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="coach-presets">
                  {GOAL_PRESETS.map((p) => (
                    <button
                      key={p.label}
                      type="button"
                      className="coach-preset-pill"
                      onClick={() => setGoalAmount(String(p.value))}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>

                <div style={{ display: 'flex', gap: '0.65rem', marginTop: '1rem', flexWrap: 'wrap' }}>
                  <button type="submit" className="btn-primary coach-btn-sm" disabled={goalLoading}>
                    <i className="fa-solid fa-calculator" style={{ marginRight: '6px' }}></i>
                    {goalLoading ? t('coach.calculating') : t('coach.btn_plan_goal')}
                  </button>
                  <button
                    type="button"
                    className="btn-outline coach-btn-sm"
                    disabled={goalSaving || !goalName.trim() || Number(goalAmount) <= 0}
                    onClick={handleSaveGoal}
                  >
                    <i className="fa-solid fa-bookmark" style={{ marginRight: '6px' }}></i>
                    {goalSaving ? t('coach.saving') : t('coach.btn_save_goal')}
                  </button>
                </div>
              </form>

              {/* Saved Goals List */}
              {savedGoals.length > 0 && (
                <div style={{ marginTop: '1.25rem', paddingTop: '1rem', borderTop: '1px solid rgba(0,0,0,0.06)' }}>
                  <div style={{ fontSize: '0.84rem', fontWeight: 700, marginBottom: '0.6rem', color: 'var(--text-main)' }}>
                    {t('coach.saved_goals_title')} ({savedGoals.length})
                  </div>
                  <div className="coach-item-list">
                    {savedGoals.map((g) => (
                      <div key={g.id} className="coach-list-row">
                        <div className="coach-list-main" style={{ cursor: 'pointer' }} onClick={() => handleInspectSavedGoal(g)}>
                          <div className="coach-list-title">{g.name}</div>
                          <div className="coach-list-sub">
                            {formatCurrency(g.target_amount)} · {g.target_months} {t('coach.months_unit')} ({formatShortVND(g.monthly_required)}/{t('coach.month_short')})
                          </div>
                        </div>
                        <div style={{ display: 'flex', gap: '0.4rem' }}>
                          <button
                            type="button"
                            className="coach-preset-pill"
                            onClick={() => handleInspectSavedGoal(g)}
                            title={t('coach.btn_plan_goal')}
                          >
                            <i className="fa-solid fa-wand-magic-sparkles"></i>
                          </button>
                          <button
                            type="button"
                            className="coach-preset-pill"
                            style={{ color: '#dc2626' }}
                            onClick={() => handleDeleteGoal(g.id)}
                            title={t('coach.delete_goal')}
                          >
                            <i className="fa-solid fa-trash-can"></i>
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Goal Plan Result */}
            <div className="coach-subpanel">
              <h4 className="coach-subpanel-title">
                <i className="fa-solid fa-route" style={{ color: 'var(--primary)' }}></i>
                {t('coach.goal_result_title')}
              </h4>

              {!goalPlan ? (
                <div className="coach-empty">{t('coach.goal_empty_prompt')}</div>
              ) : (
                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                    <strong style={{ fontSize: '1rem' }}>{goalPlan.name}</strong>
                    <span className={`coach-badge ${goalPlan.feasibility}`}>
                      {t(`coach.goal_feas_${goalPlan.feasibility}`)}
                    </span>
                  </div>

                  <div className="coach-metrics-row">
                    <div className="coach-metric-mini">
                      <div className="coach-metric-mini-label">{t('coach.monthly_needed')}</div>
                      <div className="coach-metric-mini-val">{formatCurrency(goalPlan.monthly_required)}</div>
                    </div>
                    <div className="coach-metric-mini">
                      <div className="coach-metric-mini-label">{t('coach.current_surplus')}</div>
                      <div className="coach-metric-mini-val" style={{ color: goalPlan.current_surplus >= 0 ? '#059669' : '#dc2626' }}>
                        {formatCurrency(goalPlan.current_surplus)}
                      </div>
                    </div>
                    <div className="coach-metric-mini">
                      <div className="coach-metric-mini-label">{t('coach.monthly_gap')}</div>
                      <div className="coach-metric-mini-val" style={{ color: goalPlan.monthly_gap > 0 ? '#d97706' : '#059669' }}>
                        {formatCurrency(goalPlan.monthly_gap)}
                      </div>
                    </div>
                  </div>

                  {goalPlan.feasibility === 'stretch' && (
                    <div className="coach-notice-bar" style={{ marginBottom: '0.85rem' }}>
                      <i className="fa-solid fa-clock"></i>
                      <span>
                        {t('coach.goal_stretch_hint').replace('{months}', goalPlan.recommended_months)}
                      </span>
                    </div>
                  )}

                  {goalPlan.recommended_cuts?.length > 0 && (
                    <div>
                      <div style={{ fontSize: '0.84rem', fontWeight: 700, marginBottom: '0.55rem' }}>
                        {t('coach.goal_cuts_title')}
                      </div>
                      <div className="coach-item-list">
                        {goalPlan.recommended_cuts.map((cut) => (
                          <div key={cut.category} className="coach-list-row">
                            <div className="coach-list-main">
                              <div className="coach-list-title">{getCategoryName(cut.category)}</div>
                              <div className="coach-list-sub">
                                {t('coach.avg_spend')}: {formatShortVND(cut.avg_spend)} → {t('coach.suggest_cap_short')}: <strong>{formatCurrency(cut.suggested_cap)}</strong> (-{formatShortVND(cut.cut_amount)})
                              </div>
                            </div>
                            <button
                              type="button"
                              className="btn-primary coach-btn-sm"
                              disabled={applyingCutCat === cut.category || appliedCapsMap[cut.category]}
                              onClick={() => handleApplyCutCap(cut)}
                            >
                              {appliedCapsMap[cut.category]
                                ? t('coach.applied')
                                : applyingCutCat === cut.category
                                ? t('coach.saving')
                                : t('coach.accept')}
                            </button>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="coach-two-col">
            {/* Purchase Simulator Form */}
            <div className="coach-subpanel">
              <h4 className="coach-subpanel-title">
                <i className="fa-solid fa-cart-shopping" style={{ color: 'var(--primary)' }}></i>
                {t('coach.sim_form_title')}
              </h4>
              <form onSubmit={handleSimulatePurchase}>
                <div className="coach-form-grid">
                  <div className="coach-field">
                    <label>{t('coach.sim_item_name')}</label>
                    <input
                      type="text"
                      value={simName}
                      onChange={(e) => setSimName(e.target.value)}
                      placeholder={t('coach.sim_item_ph')}
                      required
                    />
                  </div>
                  <div className="coach-field">
                    <label>{t('coach.sim_amount')}</label>
                    <input
                      type="number"
                      min="0"
                      step="any"
                      value={simAmount}
                      onChange={(e) => setSimAmount(e.target.value)}
                      placeholder="3500000"
                      required
                    />
                    <span className="coach-preview-hint">
                      {Number(simAmount) > 0 ? `≈ ${formatCurrency(Number(simAmount))}` : ''}
                    </span>
                  </div>
                  <div className="coach-field">
                    <label>{t('coach.sim_category')}</label>
                    <GlassSelect
                      value={simCategory}
                      onChange={(val) => setSimCategory(val)}
                      options={categorySelectOptions}
                      fullWidth
                      size="md"
                    />
                  </div>
                  <div className="coach-field">
                    <label>{t('coach.sim_installments')}</label>
                    <GlassSelect
                      value={simInstallments}
                      onChange={(val) => setSimInstallments(val)}
                      options={installmentOptions}
                      fullWidth
                      size="md"
                    />
                  </div>
                </div>

                <div className="coach-presets">
                  {SIM_PRESETS.map((p) => (
                    <button
                      key={p.label}
                      type="button"
                      className="coach-preset-pill"
                      onClick={() => setSimAmount(String(p.value))}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>

                <div style={{ marginTop: '1rem' }}>
                  <button type="submit" className="btn-primary coach-btn-sm" disabled={simLoading}>
                    <i className="fa-solid fa-wand-magic-sparkles" style={{ marginRight: '6px' }}></i>
                    {simLoading ? t('coach.calculating') : t('coach.btn_simulate')}
                  </button>
                </div>
              </form>
            </div>

            {/* Purchase Simulator Result */}
            <div className="coach-subpanel">
              <h4 className="coach-subpanel-title">
                <i className="fa-solid fa-clipboard-check" style={{ color: 'var(--primary)' }}></i>
                {t('coach.sim_result_title')}
              </h4>

              {!simResult ? (
                <div className="coach-empty">{t('coach.sim_empty_prompt')}</div>
              ) : (
                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                    <strong style={{ fontSize: '1rem' }}>{simResult.item_name}</strong>
                    <span className={`coach-badge ${simResult.verdict}`}>
                      {t(`coach.sim_verdict_${simResult.verdict}`)}
                    </span>
                  </div>

                  <div className="coach-metrics-row">
                    <div className="coach-metric-mini">
                      <div className="coach-metric-mini-label">{t('coach.sim_monthly_hit')}</div>
                      <div className="coach-metric-mini-val">{formatCurrency(simResult.monthly_hit)}</div>
                    </div>
                    <div className="coach-metric-mini">
                      <div className="coach-metric-mini-label">{t('coach.sim_net_before')}</div>
                      <div className="coach-metric-mini-val">{formatCurrency(simResult.projected_net_before)}</div>
                    </div>
                    <div className="coach-metric-mini">
                      <div className="coach-metric-mini-label">{t('coach.sim_net_after')}</div>
                      <div className="coach-metric-mini-val" style={{ color: simResult.projected_net_after >= 0 ? '#059669' : '#dc2626' }}>
                        {formatCurrency(simResult.projected_net_after)}
                      </div>
                    </div>
                  </div>

                  <div className="coach-item-list">
                    {simResult.cap_limit !== null && (
                      <div className="coach-list-row">
                        <div className="coach-list-main">
                          <div className="coach-list-title">
                            {t('coach.sim_cap_check').replace('{category}', getCategoryName(simResult.category))}
                          </div>
                          <div className="coach-list-sub">
                            {t('coach.projected_label')}: {formatCurrency(simResult.cat_projected_after)} / {formatCurrency(simResult.cap_limit)}
                          </div>
                        </div>
                        <span className={`coach-badge ${simResult.cap_exceeded ? 'exceeded' : 'safe'}`}>
                          {simResult.cap_exceeded
                            ? `${t('coach.over_by_short')} ${formatShortVND(simResult.cap_over_by)}`
                            : t('coach.within_cap')}
                        </span>
                      </div>
                    )}

                    {simResult.total_goal_monthly > 0 && (
                      <div className="coach-list-row">
                        <div className="coach-list-main">
                          <div className="coach-list-title">{t('coach.sim_goal_impact')}</div>
                          <div className="coach-list-sub">
                            {t('coach.goals_need_monthly')}: {formatCurrency(simResult.total_goal_monthly)}
                          </div>
                        </div>
                        <span className={`coach-badge ${simResult.impacts_goals ? 'warning' : 'safe'}`}>
                          {simResult.impacts_goals ? t('coach.impacts_goal_yes') : t('coach.impacts_goal_no')}
                        </span>
                      </div>
                    )}

                    {simResult.verdict !== 'safe' && simResult.suggested_installments > simResult.installments && (
                      <div className="coach-notice-bar" style={{ marginBottom: 0 }}>
                        <i className="fa-solid fa-lightbulb"></i>
                        <span>
                          {t('coach.sim_installment_hint').replace('{months}', simResult.suggested_installments)}
                        </span>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </section>

      {/* ==================== SECTION 3: DEEP AI COACH REPORT ==================== */}
      <section className="coach-section-card">
        <div className="coach-section-header">
          <div>
            <h2 className="coach-section-title">
              <i className="fa-solid fa-wand-magic-sparkles" style={{ color: 'var(--primary)' }}></i>
              {t('coach.title')}
            </h2>
            <p className="coach-section-subtitle">
              {t('coach.subtitle')}
              {generatedAt && (
                <span style={{ marginLeft: '8px', fontWeight: 600 }}>
                  · {t('coach.last_updated')}: {new Date(generatedAt).toLocaleString()}
                </span>
              )}
            </p>
          </div>
          <button
            className="btn-primary"
            onClick={generateInsights}
            disabled={loading}
            style={{ padding: '0.7rem 1.4rem', borderRadius: '30px' }}
          >
            {loading ? (
              <>
                <span className="spinner" style={{ borderColor: 'white', borderTopColor: 'transparent', marginRight: '8px' }}></span>
                {t('coach.btn_analyzing')}
              </>
            ) : (
              <>
                <i className="fa-solid fa-bolt" style={{ marginRight: '8px' }}></i>
                {insights ? t('coach.btn_regenerate') : t('coach.btn_generate')}
              </>
            )}
          </button>
        </div>

        {error && <div style={{ color: 'var(--error)', marginBottom: '1rem' }}>{error}</div>}

        {!insights && !loading && (
          <div style={{ textAlign: 'center', padding: '2.2rem 1.5rem', background: 'rgba(0,0,0,0.02)', borderRadius: '16px', color: 'var(--text-muted)' }}>
            <i className="fa-solid fa-robot" style={{ fontSize: '2.5rem', color: '#cbd5e1', marginBottom: '0.75rem' }}></i>
            <p style={{ margin: 0 }}>{t('coach.ready_prompt')}</p>
          </div>
        )}

        {insights && (
          <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '1.5rem' }}>
            {chartData && chartData.length > 0 && (
              <div className="coach-subpanel">
                <h4 style={{ marginTop: 0, textAlign: 'center', color: 'var(--text-color)' }}>{t('coach.spending_distribution')}</h4>
                <div style={{ height: '280px', width: '100%' }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={chartData}
                        cx="50%"
                        cy="50%"
                        innerRadius={55}
                        outerRadius={95}
                        paddingAngle={5}
                        dataKey="value"
                        nameKey="name"
                        stroke="none"
                        cornerRadius={4}
                      >
                        {chartData.map((entry, index) => (
                          <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip
                        formatter={(value, name) => [formatCurrency(value), getCategoryName(name)]}
                        contentStyle={{ borderRadius: '12px', border: 'none', boxShadow: '0 4px 20px rgba(0,0,0,0.1)' }}
                      />
                      <Legend
                        formatter={(value) => getCategoryName(value)}
                        verticalAlign="bottom"
                        height={36}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <h4 style={{ margin: 0, color: 'var(--text-color)' }}>{t('coach.action_plan')}</h4>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '1rem' }}>
                {insights.map((insight, idx) => {
                  const style = getStyle(insight.type);
                  return (
                    <div key={idx} style={{ padding: '1.25rem', background: style.bg, borderLeft: `5px solid ${style.border}`, borderRadius: '12px', boxShadow: '0 4px 15px rgba(0,0,0,0.03)' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '0.75rem' }}>
                        <div style={{ background: style.border, color: 'white', width: '34px', height: '34px', borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '1rem', flexShrink: 0 }}>
                          {getIcon(insight.type)}
                        </div>
                        <h4 style={{ margin: 0, color: style.text, fontSize: '1.05rem' }}>{insight.title}</h4>
                      </div>
                      <p style={{ margin: '0 0 0.9rem 0', fontSize: '0.92rem', color: style.desc, lineHeight: 1.5 }}>
                        {insight.description}
                      </p>
                      {insight.actionable_steps && insight.actionable_steps.length > 0 && (
                        <div style={{ background: 'rgba(255,255,255,0.65)', padding: '0.85rem', borderRadius: '8px' }}>
                          <h5 style={{ margin: '0 0 0.6rem 0', color: style.text, fontSize: '0.8rem', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                            {t('coach.action_items')}
                          </h5>
                          <ul style={{ margin: 0, padding: 0, listStyle: 'none', display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                            {insight.actionable_steps.map((step, sIdx) => (
                              <li key={sIdx} style={{ display: 'flex', alignItems: 'flex-start', gap: '8px', fontSize: '0.88rem', color: 'var(--text-color)' }}>
                                <i className="fa-regular fa-square-check" style={{ color: style.border, marginTop: '3px' }}></i>
                                <span>{step}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {suggestedCaps && suggestedCaps.length > 0 && (
              <div className="coach-subpanel">
                <h4 style={{ marginTop: 0, color: 'var(--text-color)', display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <i className="fa-solid fa-bullseye" style={{ color: 'var(--primary)' }}></i>
                  {t('coach.suggested_caps')}
                </h4>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
                  {suggestedCaps.map((cap, idx) => (
                    <div key={idx} className="coach-list-row" style={{ flexWrap: 'wrap' }}>
                      <div style={{ flex: '1 1 280px' }}>
                        <h5 style={{ margin: '0 0 0.35rem 0', color: 'var(--text-color)', fontSize: '1rem' }}>
                          {getCategoryName(cap.category)}
                        </h5>
                        <p style={{ margin: '0 0 0.35rem 0', fontSize: '0.86rem', color: 'var(--text-muted)' }}>
                          {cap.reason}
                        </p>
                        <div style={{ fontWeight: 'bold', color: 'var(--primary)', fontSize: '1.1rem' }}>
                          {formatCurrency(cap.suggested_cap)}
                        </div>
                      </div>
                      <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                        <button className="btn-outline coach-btn-sm" onClick={() => ignoreCap(cap.category)} disabled={handlingCap === cap.category}>
                          {t('coach.ignore')}
                        </button>
                        <button className="btn-primary coach-btn-sm" onClick={() => acceptCap(cap)} disabled={handlingCap === cap.category}>
                          {handlingCap === cap.category ? t('coach.saving') : t('coach.accept')}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}

export default Coach;
