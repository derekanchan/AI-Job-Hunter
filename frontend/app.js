/**
 * AI Job Hunter — Operator Review Dashboard SPA
 * Clean, modern client communicating exclusively with backend REST API contracts.
 */

(() => {
  'use strict';

  // --- State Management ---
  const state = {
    opportunities: [],
    filteredOpportunities: [],
    selectedOpportunity: null,
    selectedDoc: null,
    selectedAdaptive: null,
    selectedHistory: null,
    currentTab: 'overview',
    pendingAction: null, // { type: 'APPROVE'|'REJECT'|'HOLD', eventType: string, targetState: string }
    pendingPostApp: null, // { actionType: string, eventType: string, targetState: string }
    filters: {
      search: '',
      state: 'all',
      priority: 'all',
      recommendation: 'all'
    }
  };

  // --- DOM Element References ---
  const el = {
    healthIndicator: document.getElementById('healthIndicator'),
    healthStatusText: document.getElementById('healthStatusText'),
    btnRefreshQueue: document.getElementById('btnRefreshQueue'),
    summaryQueueCount: document.getElementById('summaryQueueCount'),
    summaryStatusLabel: document.getElementById('summaryStatusLabel'),

    // Search & Filters
    searchInput: document.getElementById('searchInput'),
    btnClearSearch: document.getElementById('btnClearSearch'),
    filterState: document.getElementById('filterState'),
    filterPriority: document.getElementById('filterPriority'),
    filterRecommendation: document.getElementById('filterRecommendation'),

    // Queue List
    queueCards: document.getElementById('queueCards'),
    queueLoadingState: document.getElementById('queueLoadingState'),
    queueEmptyState: document.getElementById('queueEmptyState'),

    // Detail Panel
    detailPanel: document.getElementById('detailPanel'),
    detailEmptyState: document.getElementById('detailEmptyState'),
    detailLoadingState: document.getElementById('detailLoadingState'),
    detailContent: document.getElementById('detailContent'),

    // Detail Header & KPIs
    detailSourceBadge: document.getElementById('detailSourceBadge'),
    detailStatusBadge: document.getElementById('detailStatusBadge'),
    detailEvaluatedDate: document.getElementById('detailEvaluatedDate'),
    detailTitle: document.getElementById('detailTitle'),
    detailCompany: document.getElementById('detailCompany'),
    detailIdTag: document.getElementById('detailIdTag'),
    btnOpenSourceUrl: document.getElementById('btnOpenSourceUrl'),
    detailScoreValue: document.getElementById('detailScoreValue'),
    detailScoreFill: document.getElementById('detailScoreFill'),
    detailPriorityBadge: document.getElementById('detailPriorityBadge'),
    detailRecommendationBadge: document.getElementById('detailRecommendationBadge'),
    detailConfidenceValue: document.getElementById('detailConfidenceValue'),
    detailEligibilityBadge: document.getElementById('detailEligibilityBadge'),
    detailEligibilityHelper: document.getElementById('detailEligibilityHelper'),

    // Action Buttons
    btnActionApprove: document.getElementById('btnActionApprove'),
    btnActionReject: document.getElementById('btnActionReject'),
    btnActionHold: document.getElementById('btnActionHold'),
    btnActionDraftSubmit: document.getElementById('btnActionDraftSubmit'),

    // Post-Application Action Buttons (Phase 3D)
    btnActionResponse: document.getElementById('btnActionResponse'),
    btnActionInterview: document.getElementById('btnActionInterview'),
    btnActionOffer: document.getElementById('btnActionOffer'),
    btnActionWon: document.getElementById('btnActionWon'),
    btnActionPostReject: document.getElementById('btnActionPostReject'),
    btnActionWithdraw: document.getElementById('btnActionWithdraw'),

    // Tabs
    tabBtns: document.querySelectorAll('.tab-btn'),
    tabPanes: document.querySelectorAll('.tab-pane'),

    // Tab Contents
    docIdDisplay: document.getElementById('docIdDisplay'),
    docCollectedDate: document.getElementById('docCollectedDate'),
    docRawContent: document.getElementById('docRawContent'),
    evidenceList: document.getElementById('evidenceList'),
    adaptiveBaseScore: document.getElementById('adaptiveBaseScore'),
    adaptiveAdjScore: document.getElementById('adaptiveAdjScore'),
    adaptiveFinalScore: document.getElementById('adaptiveFinalScore'),
    adaptiveReliabilityBadge: document.getElementById('adaptiveReliabilityBadge'),
    adaptiveExplanation: document.getElementById('adaptiveExplanation'),
    appliedSignalsList: document.getElementById('appliedSignalsList'),
    outcomeStatusBadge: document.getElementById('outcomeStatusBadge'),
    eventTimeline: document.getElementById('eventTimeline'),

    // Pipeline Analytics (Phase 5B)
    paneAnalytics: document.getElementById('paneAnalytics'),
    btnRefreshAnalytics: document.getElementById('btnRefreshAnalytics'),
    analyticsLoadingState: document.getElementById('analyticsLoadingState'),
    analyticsErrorState: document.getElementById('analyticsErrorState'),
    analyticsErrorTitle: document.getElementById('analyticsErrorTitle'),
    analyticsErrorMessage: document.getElementById('analyticsErrorMessage'),
    analyticsEmptyBanner: document.getElementById('analyticsEmptyBanner'),
    analyticsContent: document.getElementById('analyticsContent'),
    kpiTotalOpps: document.getElementById('kpiTotalOpps'),
    kpiReviewed: document.getElementById('kpiReviewed'),
    kpiReviewedRate: document.getElementById('kpiReviewedRate'),
    kpiApplications: document.getElementById('kpiApplications'),
    kpiAppRate: document.getElementById('kpiAppRate'),
    kpiResponses: document.getElementById('kpiResponses'),
    kpiResponseRate: document.getElementById('kpiResponseRate'),
    kpiInterviews: document.getElementById('kpiInterviews'),
    kpiInterviewRate: document.getElementById('kpiInterviewRate'),
    kpiOffers: document.getElementById('kpiOffers'),
    kpiOfferRate: document.getElementById('kpiOfferRate'),
    kpiWins: document.getElementById('kpiWins'),
    kpiWinRate: document.getElementById('kpiWinRate'),
    funnelBars: document.getElementById('funnelBars'),
    sourcesTableBody: document.getElementById('sourcesTableBody'),
    scoreBandsTableBody: document.getElementById('scoreBandsTableBody'),
    analyticsSignalsList: document.getElementById('analyticsSignalsList'),

    // Confirmation Modal Dialog
    decisionDialog: document.getElementById('decisionDialog'),
    dialogJobTitle: document.getElementById('dialogJobTitle'),
    dialogActionTag: document.getElementById('dialogActionTag'),
    dialogTargetState: document.getElementById('dialogTargetState'),
    dialogReason: document.getElementById('dialogReason'),
    dialogNotes: document.getElementById('dialogNotes'),
    dialogReviewer: document.getElementById('dialogReviewer'),
    btnDialogConfirm: document.getElementById('btnDialogConfirm'),
    btnDialogCancel: document.getElementById('btnDialogCancel'),
    btnDialogClose: document.getElementById('btnDialogClose'),

    // Application Submission Modal Dialog
    submissionDialog: document.getElementById('submissionDialog'),
    subDialogJobTitle: document.getElementById('subDialogJobTitle'),
    subChannelSelect: document.getElementById('subChannelSelect'),
    subConfirmationRef: document.getElementById('subConfirmationRef'),
    subCustomNotes: document.getElementById('subCustomNotes'),
    subApplicant: document.getElementById('subApplicant'),
    btnSubDialogConfirm: document.getElementById('btnSubDialogConfirm'),
    btnSubDialogCancel: document.getElementById('btnSubDialogCancel'),
    btnSubDialogClose: document.getElementById('btnSubDialogClose'),
    btnTailorAI: document.getElementById('btnTailorAI'),
    tailorLoading: document.getElementById('tailorLoading'),

    // Post-Application Modal Dialog (Phase 3D)
    postAppDialog: document.getElementById('postAppDialog'),
    postAppJobTitle: document.getElementById('postAppJobTitle'),
    postAppActionTag: document.getElementById('postAppActionTag'),
    postAppTargetState: document.getElementById('postAppTargetState'),
    groupContactName: document.getElementById('groupContactName'),
    postAppContactName: document.getElementById('postAppContactName'),
    groupInterviewStage: document.getElementById('groupInterviewStage'),
    postAppInterviewStage: document.getElementById('postAppInterviewStage'),
    groupCompensation: document.getElementById('groupCompensation'),
    postAppCompensation: document.getElementById('postAppCompensation'),
    postAppReason: document.getElementById('postAppReason'),
    postAppNotes: document.getElementById('postAppNotes'),
    postAppReviewer: document.getElementById('postAppReviewer'),
    btnPostAppConfirm: document.getElementById('btnPostAppConfirm'),
    btnPostAppCancel: document.getElementById('btnPostAppCancel'),
    btnPostAppClose: document.getElementById('btnPostAppClose'),

    // Toast Container
    toastContainer: document.getElementById('toastContainer')
  };

  // --- API Client ---
  const API = {
    async checkHealth() {
      try {
        const res = await fetch('/health');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return await res.json();
      } catch (err) {
        return { status: 'error', message: err.message };
      }
    },

    async getLiveQueue() {
      const res = await fetch('/api/v1/queue');
      if (!res.ok) throw new Error(`Failed to load rolling top-25 queue (HTTP ${res.status})`);
      return await res.json();
    },

    async getTodayOpportunities(stateFilter = null) {
      let url = '/opportunities/today';
      if (stateFilter && stateFilter !== 'all') {
        url += `?state=${encodeURIComponent(stateFilter)}`;
      }
      const res = await fetch(url);
      if (!res.ok) throw new Error(`Failed to load queue (HTTP ${res.status})`);
      return await res.json();
    },

    async getOpportunityById(id) {
      const res = await fetch(`/opportunities/${encodeURIComponent(id)}`);
      if (!res.ok) throw new Error(`Failed to load opportunity (HTTP ${res.status})`);
      return await res.json();
    },

    async getJobDocument(documentId) {
      const res = await fetch(`/jobs/${encodeURIComponent(documentId)}`);
      if (!res.ok) throw new Error(`Failed to load job document (HTTP ${res.status})`);
      return await res.json();
    },

    async getAdaptiveIntelligence(opportunityId) {
      const res = await fetch(`/opportunities/${encodeURIComponent(opportunityId)}/adaptive-intelligence`);
      if (!res.ok) throw new Error(`Failed to load adaptive intelligence (HTTP ${res.status})`);
      return await res.json();
    },

    async getOpportunityHistory(opportunityId) {
      const res = await fetch(`/opportunities/${encodeURIComponent(opportunityId)}/history`);
      if (!res.ok) throw new Error(`Failed to load history (HTTP ${res.status})`);
      return await res.json();
    },

    async getAnalyticsOverview() {
      const res = await fetch('/api/v1/analytics/overview');
      if (!res.ok) throw new Error(`Failed to load analytics (HTTP ${res.status})`);
      return await res.json();
    },

    async recordOutcomeEvent(opportunityId, payload) {
      const res = await fetch(`/opportunities/${encodeURIComponent(opportunityId)}/outcomes/events`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        let errMsg = `Failed to record decision (HTTP ${res.status})`;
        try {
          const errJson = await res.json();
          if (errJson && errJson.detail) errMsg = errJson.detail;
        } catch (_) {}
        throw new Error(errMsg);
      }
      return await res.json();
    },

    async tailorOpportunity(opportunityId) {
      const res = await fetch(`/opportunities/${encodeURIComponent(opportunityId)}/tailor`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' }
      });
      if (!res.ok) {
        let errMsg = `Tailoring failed (HTTP ${res.status})`;
        try {
          const errJson = await res.json();
          if (errJson && errJson.detail) errMsg = errJson.detail;
        } catch (_) {}
        throw new Error(errMsg);
      }
      return await res.json();
    },

    async submitApplication(opportunityId, payload) {
      const res = await fetch(`/opportunities/${encodeURIComponent(opportunityId)}/submissions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        let errMsg = `Failed to submit application (HTTP ${res.status})`;
        try {
          const errJson = await res.json();
          if (errJson && errJson.detail) errMsg = errJson.detail;
        } catch (_) {}
        throw new Error(errMsg);
      }
      return await res.json();
    }
  };

  // --- UI Notification Helper ---
  function showToast(message, type = 'info') {
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;

    const icon = document.createElement('span');
    icon.textContent = type === 'success' ? '✓' : (type === 'error' ? '✕' : 'ℹ');

    const text = document.createElement('span');
    text.textContent = message;

    toast.appendChild(icon);
    toast.appendChild(text);
    el.toastContainer.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(10px)';
      toast.style.transition = 'all 0.2s ease';
      setTimeout(() => toast.remove(), 200);
    }, 4000);
  }

  // --- Safe Text Node Escaping ---
  function safeText(str, fallback = '--') {
    return (str !== null && str !== undefined && String(str).trim() !== '') ? String(str) : fallback;
  }

  function formatRate(rate) {
    if (rate === null || rate === undefined || isNaN(rate)) return '--';
    return `${(Number(rate) * 100).toFixed(1)}%`;
  }

  // --- Health Check Execution ---
  async function updateHealthStatus() {
    const data = await API.checkHealth();
    if (data.status === 'ok') {
      el.healthIndicator.className = 'health-indicator healthy';
      el.healthStatusText.textContent = 'API Online';
    } else {
      el.healthIndicator.className = 'health-indicator unhealthy';
      el.healthStatusText.textContent = 'API Unavailable';
    }
  }

  // --- Queue Loading and Rendering ---
  async function loadQueue() {
    el.queueLoadingState.style.display = 'block';
    el.queueEmptyState.style.display = 'none';
    el.queueCards.innerHTML = '';
    el.summaryStatusLabel.textContent = 'Refreshing...';

    try {
      const data = await API.getLiveQueue();
      state.opportunities = data.queue || [];
      state.queueCapacity = data.capacity || 25;
      applyFilters();
      el.summaryStatusLabel.textContent = 'Active';
    } catch (err) {
      showToast(err.message, 'error');
      el.queueEmptyState.style.display = 'block';
      el.summaryStatusLabel.textContent = 'Error';
    } finally {
      el.queueLoadingState.style.display = 'none';
    }
  }

  function applyFilters() {
    const { search, priority, recommendation } = state.filters;
    const query = search.toLowerCase().trim();

    state.filteredOpportunities = state.opportunities.filter(opp => {
      // Search title / company
      const title = (opp.job_title || '').toLowerCase();
      const company = (opp.company || '').toLowerCase();
      if (query && !title.includes(query) && !company.includes(query)) {
        return false;
      }

      // Priority filter
      if (priority !== 'all') {
        if ((opp.priority || '').toLowerCase() !== priority.toLowerCase()) return false;
      }

      // Recommendation filter
      if (recommendation !== 'all') {
        if ((opp.recommendation || '').toLowerCase() !== recommendation.toLowerCase()) return false;
      }

      return true;
    });

    renderQueueCards();
    el.summaryQueueCount.textContent = `${state.filteredOpportunities.length} / ${state.queueCapacity || 25}`;
  }

  function renderQueueCards() {
    el.queueCards.innerHTML = '';

    if (state.filteredOpportunities.length === 0) {
      el.queueEmptyState.style.display = 'block';
      return;
    }
    el.queueEmptyState.style.display = 'none';

    state.filteredOpportunities.forEach(opp => {
      const card = document.createElement('div');
      const isSelected = state.selectedOpportunity && state.selectedOpportunity.id === opp.id;
      card.className = `queue-card ${isSelected ? 'active' : ''}`;
      card.setAttribute('role', 'listitem');
      card.setAttribute('tabindex', '0');

      // Top Row
      const cardTop = document.createElement('div');
      cardTop.className = 'card-top';

      if (opp.queue_position !== undefined && opp.queue_position !== null) {
        const rankBadge = document.createElement('div');
        rankBadge.className = 'card-rank-badge';
        rankBadge.textContent = `#${opp.queue_position}`;
        rankBadge.title = `Top-25 Queue Position: #${opp.queue_position}`;
        cardTop.appendChild(rankBadge);
      }

      const titleGroup = document.createElement('div');
      const titleEl = document.createElement('div');
      titleEl.className = 'card-title';
      titleEl.textContent = safeText(opp.job_title, 'Untitled Position');

      const companyEl = document.createElement('div');
      companyEl.className = 'card-company';
      companyEl.textContent = safeText(opp.company, 'Unknown Company');

      titleGroup.appendChild(titleEl);
      titleGroup.appendChild(companyEl);

      const scoreEl = document.createElement('div');
      scoreEl.className = 'card-score-badge';
      scoreEl.textContent = `${Number(opp.opportunity_score).toFixed(1)}`;
      scoreEl.title = `Score: ${opp.opportunity_score} / 100`;

      cardTop.appendChild(titleGroup);
      cardTop.appendChild(scoreEl);

      // Badges Row
      const badgesRow = document.createElement('div');
      badgesRow.className = 'card-badges';

      const priorityBadge = document.createElement('span');
      priorityBadge.className = `badge badge-priority ${(opp.priority || '').toLowerCase()}`;
      priorityBadge.textContent = opp.priority || 'LOW';

      const recBadge = document.createElement('span');
      recBadge.className = `badge badge-rec ${(opp.recommendation || '').toLowerCase()}`;
      recBadge.textContent = opp.recommendation || 'SKIP';

      const statusBadge = document.createElement('span');
      statusBadge.className = 'badge badge-status';
      statusBadge.textContent = (opp.status || 'queued').toUpperCase();

      badgesRow.appendChild(priorityBadge);
      badgesRow.appendChild(recBadge);
      badgesRow.appendChild(statusBadge);

      card.appendChild(cardTop);
      card.appendChild(badgesRow);

      // Selection Handlers
      const selectCard = () => {
        document.querySelectorAll('.queue-card').forEach(c => c.classList.remove('active'));
        card.classList.add('active');
        selectOpportunity(opp.id);
      };

      card.addEventListener('click', selectCard);
      card.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          selectCard();
        }
      });

      el.queueCards.appendChild(card);
    });
  }

  // --- Opportunity Detail Selection & Rendering ---
  async function selectOpportunity(opportunityId) {
    el.detailEmptyState.style.display = 'none';
    el.detailLoadingState.style.display = 'block';
    el.detailContent.style.display = 'none';

    try {
      const opp = await API.getOpportunityById(opportunityId);
      state.selectedOpportunity = opp;

      // Parallel fetch of ancillary details
      const [docData, adaptiveData, historyData] = await Promise.allSettled([
        opp.source_document_id ? API.getJobDocument(opp.source_document_id) : Promise.resolve(null),
        API.getAdaptiveIntelligence(opp.id),
        API.getOpportunityHistory(opp.id)
      ]);

      state.selectedDoc = docData.status === 'fulfilled' ? docData.value : null;
      state.selectedAdaptive = adaptiveData.status === 'fulfilled' ? adaptiveData.value : null;
      state.selectedHistory = historyData.status === 'fulfilled' ? historyData.value : null;

      renderDetailHeaderAndKPIs(opp, state.selectedDoc);
      renderOverviewTab(state.selectedDoc);
      renderEvidenceTab(state.selectedDoc);
      renderAdaptiveTab(state.selectedAdaptive);
      renderHistoryTab(state.selectedHistory);

      el.detailLoadingState.style.display = 'none';
      el.detailContent.style.display = 'flex';
    } catch (err) {
      showToast(err.message, 'error');
      el.detailLoadingState.style.display = 'none';
      el.detailEmptyState.style.display = 'block';
    }
  }

  function renderDetailHeaderAndKPIs(opp, docData) {
    el.detailTitle.textContent = safeText(opp.job_title, 'Untitled Position');
    el.detailCompany.textContent = safeText(opp.company, 'Unknown Company');
    el.detailIdTag.textContent = `ID: ${opp.id.substring(0, 8)}...`;
    el.detailStatusBadge.textContent = (opp.status || 'QUEUED').toUpperCase();

    if (opp.evaluated_at) {
      el.detailEvaluatedDate.textContent = `Evaluated: ${new Date(opp.evaluated_at).toLocaleString()}`;
    } else {
      el.detailEvaluatedDate.textContent = 'Evaluated: --';
    }

    if (docData && docData.document) {
      const source = docData.document.source_name || docData.document.source || 'ATS';
      el.detailSourceBadge.textContent = source.toUpperCase();
      if (docData.document.source_url) {
        el.btnOpenSourceUrl.href = docData.document.source_url;
        el.btnOpenSourceUrl.style.display = 'inline-flex';
      } else {
        el.btnOpenSourceUrl.style.display = 'none';
      }
    } else {
      el.detailSourceBadge.textContent = 'ATS';
      el.btnOpenSourceUrl.style.display = 'none';
    }

    // Scores & KPIs
    const score = Number(opp.opportunity_score || 0);
    el.detailScoreValue.textContent = score.toFixed(1);
    el.detailScoreFill.style.width = `${Math.min(Math.max(score, 0), 100)}%`;

    el.detailPriorityBadge.className = `badge badge-priority badge-lg ${(opp.priority || '').toLowerCase()}`;
    el.detailPriorityBadge.textContent = opp.priority || 'LOW';

    el.detailRecommendationBadge.className = `badge badge-rec badge-lg ${(opp.recommendation || '').toLowerCase()}`;
    el.detailRecommendationBadge.textContent = opp.recommendation || 'SKIP';

    const confidence = opp.recommendation_confidence !== undefined ? opp.recommendation_confidence : 1.0;
    el.detailConfidenceValue.textContent = Number(confidence).toFixed(2);

    const isEligible = (opp.priority || '').toUpperCase() !== 'DISQUALIFIED';
    el.detailEligibilityBadge.className = `badge badge-eligibility ${isEligible ? 'eligible' : 'disqualified'}`;
    el.detailEligibilityBadge.textContent = isEligible ? 'ELIGIBLE' : 'DISQUALIFIED';
    el.detailEligibilityHelper.textContent = isEligible ? 'Passed capability rules' : 'Role-fit gate: non-matching';

    // Dynamic Action Button Visibility based on authoritative lifecycle status
    const currentStatus = (state.selectedHistory?.outcome?.current_status || opp.pipeline_status || '').toLowerCase();

    // Reset all buttons
    el.btnActionApprove.style.display = 'none';
    el.btnActionReject.style.display = 'none';
    el.btnActionHold.style.display = 'none';
    el.btnActionDraftSubmit.style.display = 'none';
    el.btnActionResponse.style.display = 'none';
    el.btnActionInterview.style.display = 'none';
    el.btnActionOffer.style.display = 'none';
    el.btnActionWon.style.display = 'none';
    el.btnActionPostReject.style.display = 'none';
    el.btnActionWithdraw.style.display = 'none';

    if (currentStatus === 'queued' || currentStatus === 'selected') {
      el.btnActionApprove.style.display = 'inline-flex';
      el.btnActionReject.style.display = 'inline-flex';
      el.btnActionHold.style.display = 'inline-flex';
    } else if (currentStatus === 'reviewed') {
      el.btnActionDraftSubmit.style.display = 'inline-flex';
      el.btnActionReject.style.display = 'inline-flex';
      el.btnActionHold.style.display = 'inline-flex';
    } else if (currentStatus === 'applied') {
      el.btnActionResponse.style.display = 'inline-flex';
      el.btnActionInterview.style.display = 'inline-flex';
      el.btnActionOffer.style.display = 'inline-flex';
      el.btnActionWon.style.display = 'inline-flex';
      el.btnActionPostReject.style.display = 'inline-flex';
      el.btnActionWithdraw.style.display = 'inline-flex';
    } else if (currentStatus === 'response_received') {
      el.btnActionInterview.style.display = 'inline-flex';
      el.btnActionOffer.style.display = 'inline-flex';
      el.btnActionPostReject.style.display = 'inline-flex';
      el.btnActionWithdraw.style.display = 'inline-flex';
    } else if (currentStatus === 'interview') {
      el.btnActionInterview.style.display = 'inline-flex';
      el.btnActionOffer.style.display = 'inline-flex';
      el.btnActionWon.style.display = 'inline-flex';
      el.btnActionPostReject.style.display = 'inline-flex';
      el.btnActionWithdraw.style.display = 'inline-flex';
    } else if (currentStatus === 'offer') {
      el.btnActionWon.style.display = 'inline-flex';
      el.btnActionPostReject.style.display = 'inline-flex';
      el.btnActionWithdraw.style.display = 'inline-flex';
    }
    // Terminal states (won, rejected, withdrawn, no_response, expired) display no action buttons.
  }

  function renderOverviewTab(docData) {
    if (!docData || !docData.document) {
      el.docIdDisplay.textContent = 'Unavailable';
      el.docCollectedDate.textContent = '--';
      el.docRawContent.textContent = 'Raw job description not available for this record.';
      return;
    }
    const doc = docData.document;
    el.docIdDisplay.textContent = doc.id;
    el.docCollectedDate.textContent = doc.collected_at ? new Date(doc.collected_at).toLocaleString() : '--';
    el.docRawContent.textContent = doc.raw_content || 'No text content found in document.';
  }

  function renderEvidenceTab(docData) {
    el.evidenceList.innerHTML = '';
    if (!docData || !docData.evidence || docData.evidence.length === 0) {
      const p = document.createElement('p');
      p.className = 'text-muted';
      p.textContent = 'No extracted evidence records linked to this document.';
      el.evidenceList.appendChild(p);
      return;
    }

    docData.evidence.forEach(item => {
      const card = document.createElement('div');
      card.className = 'evidence-card';

      const header = document.createElement('div');
      header.className = 'evidence-header';

      const cat = document.createElement('span');
      cat.className = 'evidence-category';
      cat.textContent = item.category || 'SKILL';

      const conf = document.createElement('span');
      conf.className = 'evidence-confidence';
      conf.textContent = `Confidence: ${(Number(item.confidence || 1.0) * 100).toFixed(0)}%`;

      header.appendChild(cat);
      header.appendChild(conf);

      const val = document.createElement('div');
      val.className = 'evidence-value';
      val.textContent = item.capability_name || item.extracted_value || 'Capability';

      card.appendChild(header);
      card.appendChild(val);

      if (item.supporting_text) {
        const text = document.createElement('div');
        text.className = 'evidence-text';
        text.textContent = `"${item.supporting_text}"`;
        card.appendChild(text);
      }

      el.evidenceList.appendChild(card);
    });
  }

  function renderAdaptiveTab(adaptive) {
    el.appliedSignalsList.innerHTML = '';

    if (!adaptive) {
      el.adaptiveBaseScore.textContent = '--';
      el.adaptiveAdjScore.textContent = '--';
      el.adaptiveFinalScore.textContent = '--';
      el.adaptiveReliabilityBadge.textContent = 'UNAVAILABLE';
      el.adaptiveExplanation.textContent = 'Adaptive intelligence signals not calculated for this record.';
      return;
    }

    el.adaptiveBaseScore.textContent = Number(adaptive.base_score || 0).toFixed(1);
    const adj = Number(adaptive.historical_adjustment || 0);
    el.adaptiveAdjScore.textContent = `${adj >= 0 ? '+' : ''}${adj.toFixed(1)}`;
    el.adaptiveFinalScore.textContent = Number(adaptive.adaptive_score || 0).toFixed(1);

    el.adaptiveReliabilityBadge.className = 'badge';
    el.adaptiveReliabilityBadge.textContent = (adaptive.reliability || 'ESTIMATED').toUpperCase();
    el.adaptiveExplanation.textContent = adaptive.explanation || 'Score computed with empirical conversion signals.';

    const signals = adaptive.applied_signals || [];
    if (signals.length === 0) {
      const p = document.createElement('p');
      p.className = 'text-muted';
      p.textContent = 'No adjustment signals applied to this opportunity.';
      el.appliedSignalsList.appendChild(p);
      return;
    }

    signals.forEach(sig => {
      const card = document.createElement('div');
      card.className = 'signal-card';

      const info = document.createElement('div');
      info.className = 'signal-info';

      const key = document.createElement('span');
      key.className = 'signal-key';
      key.textContent = sig.signal_key;

      const desc = document.createElement('span');
      desc.className = 'signal-desc';
      desc.textContent = sig.description || '';

      info.appendChild(key);
      info.appendChild(desc);

      const delta = Number(sig.score_delta || 0);
      const adjEl = document.createElement('span');
      adjEl.className = `signal-adj ${delta >= 0 ? 'pos' : 'neg'}`;
      adjEl.textContent = `${delta >= 0 ? '+' : ''}${delta.toFixed(1)}`;

      card.appendChild(info);
      card.appendChild(adjEl);
      el.appliedSignalsList.appendChild(card);
    });
  }

  function renderHistoryTab(history) {
    el.eventTimeline.innerHTML = '';

    if (!history || !history.outcome) {
      el.outcomeStatusBadge.textContent = 'UNKNOWN';
      const p = document.createElement('p');
      p.className = 'text-muted';
      p.textContent = 'No historical outcome lifecycle events recorded.';
      el.eventTimeline.appendChild(p);
      return;
    }

    const currentStatus = history.outcome.current_status || 'SELECTED';
    el.outcomeStatusBadge.className = 'badge';
    el.outcomeStatusBadge.textContent = currentStatus.toUpperCase();

    const events = history.events || [];
    if (events.length === 0) {
      const p = document.createElement('p');
      p.className = 'text-muted';
      p.textContent = 'No event audit trail items found.';
      el.eventTimeline.appendChild(p);
      return;
    }

    events.forEach(evt => {
      const item = document.createElement('div');
      item.className = 'timeline-item';

      const header = document.createElement('div');
      header.className = 'timeline-header';

      const type = document.createElement('span');
      type.className = 'timeline-event-type';
      type.textContent = (evt.event_type || 'EVENT').toUpperCase();

      const time = document.createElement('span');
      time.className = 'timeline-time';
      time.textContent = evt.occurred_at ? new Date(evt.occurred_at).toLocaleString() : '--';

      header.appendChild(type);
      header.appendChild(time);
      item.appendChild(header);

      if (evt.reason) {
        const reason = document.createElement('div');
        reason.className = 'timeline-reason';
        reason.textContent = `Reason: ${evt.reason}`;
        item.appendChild(reason);
      }

      if (evt.metadata && Object.keys(evt.metadata).length > 0) {
        const metaStr = JSON.stringify(evt.metadata);
        if (metaStr !== '{}') {
          const meta = document.createElement('div');
          meta.className = 'timeline-reason';
          meta.textContent = `Metadata: ${metaStr}`;
          item.appendChild(meta);
        }
      }

      el.eventTimeline.appendChild(item);
    });
  }

  // --- Pipeline Conversion Analytics Rendering (Phase 5B) ---
  async function renderAnalyticsTab() {
    if (!el.paneAnalytics) return;

    // 1. Enter loading state
    el.analyticsLoadingState.style.display = 'block';
    el.analyticsErrorState.style.display = 'none';
    el.analyticsEmptyBanner.style.display = 'none';
    el.analyticsContent.style.display = 'none';

    try {
      const data = await API.getAnalyticsOverview();
      const funnel = data.funnel || {};

      // 2. Populate KPI Cards
      el.kpiTotalOpps.textContent = safeText(funnel.total_opportunities ?? data.total_opportunities, '0');
      el.kpiReviewed.textContent = safeText(funnel.opportunities_reviewed, '0');
      el.kpiReviewedRate.textContent = funnel.review_rate !== null ? `Review Rate: ${formatRate(funnel.review_rate)}` : '--';

      el.kpiApplications.textContent = safeText(funnel.applications_submitted, '0');
      el.kpiAppRate.textContent = funnel.application_rate !== null ? `App Rate: ${formatRate(funnel.application_rate)}` : '--';

      el.kpiResponses.textContent = safeText(funnel.responses_received, '0');
      el.kpiResponseRate.textContent = funnel.response_rate !== null ? `Resp Rate: ${formatRate(funnel.response_rate)}` : '--';

      el.kpiInterviews.textContent = safeText(funnel.interviews_held, '0');
      el.kpiInterviewRate.textContent = funnel.interview_rate !== null ? `Interview Rate: ${formatRate(funnel.interview_rate)}` : '--';

      el.kpiOffers.textContent = safeText(funnel.offers_received, '0');
      el.kpiOfferRate.textContent = funnel.offer_rate !== null ? `Offer Rate: ${formatRate(funnel.offer_rate)}` : '--';

      el.kpiWins.textContent = safeText(funnel.wins_secured, '0');
      el.kpiWinRate.textContent = funnel.win_rate !== null ? `Win Rate: ${formatRate(funnel.win_rate)}` : '--';

      // 3. Truthful Empty Telemetry Handling
      const hasTelemetry = Number(funnel.applications_submitted || 0) > 0;
      if (!hasTelemetry) {
        el.analyticsEmptyBanner.style.display = 'block';
      } else {
        el.analyticsEmptyBanner.style.display = 'none';
      }

      // 4. Render Funnel Steps Visualization
      el.funnelBars.innerHTML = '';
      const totalBaseline = Math.max(Number(funnel.total_opportunities || 0), 1);

      const funnelSteps = [
        { label: '1. Ingested & Evaluated', count: funnel.total_opportunities || 0, rate: null, color: '#38bdf8' },
        { label: '2. Reviewed by Operator', count: funnel.opportunities_reviewed || 0, rate: funnel.review_rate, color: '#818cf8' },
        { label: '3. Applications Submitted', count: funnel.applications_submitted || 0, rate: funnel.application_rate, color: '#a78bfa' },
        { label: '4. Recruiter Responses', count: funnel.responses_received || 0, rate: funnel.response_rate, color: '#f59e0b' },
        { label: '5. Interviews Conducted', count: funnel.interviews_held || 0, rate: funnel.interview_rate, color: '#ec4899' },
        { label: '6. Offers Extended', count: funnel.offers_received || 0, rate: funnel.offer_rate, color: '#06b6d4' },
        { label: '7. Offers Won / Hired', count: funnel.wins_secured || 0, rate: funnel.win_rate, color: '#10b981' }
      ];

      funnelSteps.forEach(step => {
        const stepEl = document.createElement('div');
        stepEl.className = 'funnel-step';

        const headerEl = document.createElement('div');
        headerEl.className = 'funnel-step-header';

        const labelSpan = document.createElement('span');
        labelSpan.textContent = step.label;

        const countSpan = document.createElement('span');
        countSpan.className = 'funnel-step-count';
        const rateSuffix = step.rate !== null ? ` (${formatRate(step.rate)})` : '';
        countSpan.textContent = `${step.count}${rateSuffix}`;

        headerEl.appendChild(labelSpan);
        headerEl.appendChild(countSpan);

        const barBg = document.createElement('div');
        barBg.className = 'funnel-bar-bg';

        const barFill = document.createElement('div');
        barFill.className = 'funnel-bar-fill';
        const fillWidth = (funnel.total_opportunities || 0) > 0
          ? Math.min(Math.max((step.count / totalBaseline) * 100, 0), 100)
          : 0;
        barFill.style.width = `${fillWidth}%`;
        barFill.style.backgroundColor = step.color;

        barBg.appendChild(barFill);
        stepEl.appendChild(headerEl);
        stepEl.appendChild(barBg);
        el.funnelBars.appendChild(stepEl);
      });

      // 5. Render Sources Table
      el.sourcesTableBody.innerHTML = '';
      const sources = data.sources || [];
      if (sources.length === 0) {
        const emptyRow = document.createElement('tr');
        const emptyCell = document.createElement('td');
        emptyCell.colSpan = 7;
        emptyCell.className = 'text-muted';
        emptyCell.textContent = 'No source breakdown records available.';
        emptyRow.appendChild(emptyCell);
        el.sourcesTableBody.appendChild(emptyRow);
      } else {
        sources.forEach(src => {
          const row = document.createElement('tr');

          const tdSrc = document.createElement('td');
          tdSrc.style.fontWeight = '600';
          tdSrc.textContent = src.dimension_value || 'unknown';

          const tdOpps = document.createElement('td');
          tdOpps.textContent = safeText(src.total_opportunities, '0');

          const tdApps = document.createElement('td');
          tdApps.textContent = safeText(src.applications, '0');

          const tdResp = document.createElement('td');
          tdResp.textContent = safeText(src.responses, '0');

          const tdInt = document.createElement('td');
          tdInt.textContent = safeText(src.interviews, '0');

          const tdWins = document.createElement('td');
          tdWins.textContent = safeText(src.wins, '0');

          const tdRate = document.createElement('td');
          tdRate.textContent = formatRate(src.response_rate);

          row.appendChild(tdSrc);
          row.appendChild(tdOpps);
          row.appendChild(tdApps);
          row.appendChild(tdResp);
          row.appendChild(tdInt);
          row.appendChild(tdWins);
          row.appendChild(tdRate);

          el.sourcesTableBody.appendChild(row);
        });
      }

      // 6. Render Score Bands Table
      el.scoreBandsTableBody.innerHTML = '';
      const bands = data.score_bands || [];
      if (bands.length === 0) {
        const emptyRow = document.createElement('tr');
        const emptyCell = document.createElement('td');
        emptyCell.colSpan = 7;
        emptyCell.className = 'text-muted';
        emptyCell.textContent = 'No score band records available.';
        emptyRow.appendChild(emptyCell);
        el.scoreBandsTableBody.appendChild(emptyRow);
      } else {
        bands.forEach(band => {
          const row = document.createElement('tr');

          const tdBand = document.createElement('td');
          tdBand.style.fontWeight = '600';
          tdBand.textContent = band.band_name || `${band.min_score}-${band.max_score}`;

          const tdOpps = document.createElement('td');
          tdOpps.textContent = safeText(band.total_opportunities, '0');

          const tdApps = document.createElement('td');
          tdApps.textContent = safeText(band.applications, '0');

          const tdResp = document.createElement('td');
          tdResp.textContent = safeText(band.responses, '0');

          const tdInt = document.createElement('td');
          tdInt.textContent = safeText(band.interviews, '0');

          const tdWins = document.createElement('td');
          tdWins.textContent = safeText(band.wins, '0');

          const tdRate = document.createElement('td');
          tdRate.textContent = formatRate(band.win_rate);

          row.appendChild(tdBand);
          row.appendChild(tdOpps);
          row.appendChild(tdApps);
          row.appendChild(tdResp);
          row.appendChild(tdInt);
          row.appendChild(tdWins);
          row.appendChild(tdRate);

          el.scoreBandsTableBody.appendChild(row);
        });
      }

      // 7. Render Empirical Signals List
      el.analyticsSignalsList.innerHTML = '';
      const signals = data.signals || [];
      if (signals.length === 0) {
        const p = document.createElement('p');
        p.className = 'text-muted';
        p.textContent = 'No empirical outcome signals recorded.';
        el.analyticsSignalsList.appendChild(p);
      } else {
        signals.forEach(sig => {
          const card = document.createElement('div');
          card.className = 'signal-card';

          const info = document.createElement('div');
          info.className = 'signal-info';

          const keySpan = document.createElement('span');
          keySpan.className = 'signal-key';
          keySpan.textContent = `[${(sig.signal_type || 'SIGNAL').toUpperCase()}] ${sig.dimension}:${sig.key}`;

          const descSpan = document.createElement('span');
          descSpan.className = 'signal-desc';
          descSpan.textContent = sig.description || '';

          info.appendChild(keySpan);
          info.appendChild(descSpan);

          const relSpan = document.createElement('span');
          relSpan.className = `badge ${(sig.reliability || 'insufficient').toLowerCase()}`;
          relSpan.textContent = (sig.reliability || 'ESTIMATED').toUpperCase();

          card.appendChild(info);
          card.appendChild(relSpan);
          el.analyticsSignalsList.appendChild(card);
        });
      }

      // 8. Reveal content
      el.analyticsContent.style.display = 'block';
    } catch (err) {
      el.analyticsErrorTitle.textContent = 'Failed to load analytics';
      el.analyticsErrorMessage.textContent = err.message || 'Error fetching telemetry data from API.';
      el.analyticsErrorState.style.display = 'block';
    } finally {
      el.analyticsLoadingState.style.display = 'none';
    }
  }

  // --- Decision Action Handlers ---
  function openDecisionModal(actionType, eventType, targetState) {
    if (!state.selectedOpportunity) {
      showToast('Please select an opportunity first.', 'error');
      return;
    }

    state.pendingAction = { actionType, eventType, targetState };
    el.dialogJobTitle.textContent = state.selectedOpportunity.job_title || 'Selected Position';
    el.dialogActionTag.className = `action-tag ${actionType.toLowerCase()}`;
    el.dialogActionTag.textContent = actionType;
    el.dialogTargetState.textContent = targetState;
    el.dialogReason.value = '';
    el.dialogNotes.value = '';

    if (typeof el.decisionDialog.showModal === 'function') {
      el.decisionDialog.showModal();
    } else {
      el.decisionDialog.setAttribute('open', '');
    }
  }

  function closeDecisionModal() {
    state.pendingAction = null;
    if (typeof el.decisionDialog.close === 'function') {
      el.decisionDialog.close();
    } else {
      el.decisionDialog.removeAttribute('open');
    }
  }

  async function executeDecision() {
    if (!state.pendingAction || !state.selectedOpportunity) return;
    const { actionType, eventType } = state.pendingAction;
    const oppId = state.selectedOpportunity.id;

    const payload = {
      event_type: eventType,
      reason: el.dialogReason.value.trim() || null,
      notes: el.dialogNotes.value.trim() || null,
      metadata: {
        verdict: actionType,
        reviewer: el.dialogReviewer.value.trim() || 'Operator',
        recorded_at: new Date().toISOString()
      }
    };

    closeDecisionModal();

    try {
      el.detailLoadingState.style.display = 'block';
      el.detailContent.style.display = 'none';

      await API.recordOutcomeEvent(oppId, payload);
      showToast(`Decision recorded: ${actionType}`, 'success');

      // Refresh opportunity and queue
      await selectOpportunity(oppId);
      await loadQueue();
    } catch (err) {
      showToast(err.message, 'error');
      el.detailLoadingState.style.display = 'none';
      el.detailContent.style.display = 'flex';
    }
  }

  // --- Application Submission Modal Handlers ---
  function openSubmissionModal() {
    if (!state.selectedOpportunity) {
      showToast('Please select an opportunity first.', 'error');
      return;
    }

    const opp = state.selectedOpportunity;
    el.subDialogJobTitle.textContent = `${opp.job_title || 'Position'} @ ${opp.company_name || 'Company'}`;
    el.subConfirmationRef.value = '';

    // Detect channel from source
    const sourceStr = (opp.source || '').toLowerCase();
    if (sourceStr.includes('greenhouse')) {
      el.subChannelSelect.value = 'greenhouse';
    } else if (sourceStr.includes('lever')) {
      el.subChannelSelect.value = 'lever';
    } else if (sourceStr.includes('ashby')) {
      el.subChannelSelect.value = 'ashby';
    } else {
      el.subChannelSelect.value = 'company_portal';
    }

    // Synthesize evidence-backed tailoring draft parameters
    let tailoredNotes = `Tailored application notes for ${opp.job_title || 'Role'} at ${opp.company_name || 'Company'}:\n`;
    tailoredNotes += `• Core Focus: SEO architecture, digital marketing strategy, automation.\n`;
    if (state.selectedDoc && state.selectedDoc.evidence && state.selectedDoc.evidence.length > 0) {
      const matchedSkills = state.selectedDoc.evidence
        .map(e => e.capability_name || e.extracted_value)
        .filter(Boolean)
        .slice(0, 5);
      if (matchedSkills.length > 0) {
        tailoredNotes += `• Key Matched Capabilities: ${matchedSkills.join(', ')}\n`;
      }
    }
    tailoredNotes += `• Supporting Technical Skills: Python automation, WordPress engineering, HTML/CSS scripting.`;
    el.subCustomNotes.value = tailoredNotes;

    if (typeof el.submissionDialog.showModal === 'function') {
      el.submissionDialog.showModal();
    } else {
      el.submissionDialog.setAttribute('open', '');
    }
  }

  function closeSubmissionModal() {
    if (typeof el.submissionDialog.close === 'function') {
      el.submissionDialog.close();
    } else {
      el.submissionDialog.removeAttribute('open');
    }
  }

  async function executeSubmission() {
    if (!state.selectedOpportunity) return;
    const oppId = state.selectedOpportunity.id;

    const payload = {
      submission_channel: el.subChannelSelect.value,
      confirmation_reference: el.subConfirmationRef.value.trim() || null,
      customized_notes: el.subCustomNotes.value.trim() || null,
      applicant: el.subApplicant.value.trim() || 'Operator'
    };

    closeSubmissionModal();

    try {
      el.detailLoadingState.style.display = 'block';
      el.detailContent.style.display = 'none';

      const result = await API.submitApplication(oppId, payload);
      showToast(`Application recorded: Submitted via ${result.submission_channel}`, 'success');

      // Refresh opportunity and queue
      await selectOpportunity(oppId);
      await loadQueue();
    } catch (err) {
      showToast(err.message, 'error');
      el.detailLoadingState.style.display = 'none';
      el.detailContent.style.display = 'flex';
    }
  }

  // --- Post-Application Modal Handlers (Phase 3D) ---
  function openPostAppModal(actionType, eventType, targetState, opts = {}) {
    if (!state.selectedOpportunity) {
      showToast('Please select an opportunity first.', 'error');
      return;
    }

    const opp = state.selectedOpportunity;
    state.pendingPostApp = { actionType, eventType, targetState };

    el.postAppJobTitle.textContent = `${opp.job_title || 'Position'} @ ${opp.company_name || 'Company'}`;
    el.postAppActionTag.className = `action-tag ${eventType}`;
    el.postAppActionTag.textContent = actionType;
    el.postAppTargetState.textContent = targetState;
    el.postAppReason.value = opts.defaultReason || '';
    el.postAppNotes.value = '';
    el.postAppContactName.value = '';
    el.postAppCompensation.value = '';

    el.groupInterviewStage.style.display = eventType === 'interview' ? 'flex' : 'none';
    el.groupCompensation.style.display = (eventType === 'offer' || eventType === 'won') ? 'flex' : 'none';
    el.groupContactName.style.display = (eventType === 'response_received' || eventType === 'interview' || eventType === 'offer') ? 'flex' : 'none';

    if (typeof el.postAppDialog.showModal === 'function') {
      el.postAppDialog.showModal();
    } else {
      el.postAppDialog.setAttribute('open', '');
    }
  }

  function closePostAppModal() {
    state.pendingPostApp = null;
    if (typeof el.postAppDialog.close === 'function') {
      el.postAppDialog.close();
    } else {
      el.postAppDialog.removeAttribute('open');
    }
  }

  async function executePostAppEvent() {
    if (!state.pendingPostApp || !state.selectedOpportunity) return;
    const { actionType, eventType } = state.pendingPostApp;
    const oppId = state.selectedOpportunity.id;

    const payload = {
      event_type: eventType,
      reason: el.postAppReason.value.trim() || null,
      notes: el.postAppNotes.value.trim() || null,
      earned_compensation: el.postAppCompensation.value ? Number(el.postAppCompensation.value) : null,
      metadata: {
        recorded_by: el.postAppReviewer.value.trim() || 'Operator',
        contact_name: el.postAppContactName.value.trim() || null,
        interview_stage: eventType === 'interview' ? el.postAppInterviewStage.value : null,
        recorded_at: new Date().toISOString()
      }
    };

    closePostAppModal();

    try {
      el.detailLoadingState.style.display = 'block';
      el.detailContent.style.display = 'none';

      await API.recordOutcomeEvent(oppId, payload);
      showToast(`Lifecycle event recorded: ${actionType}`, 'success');

      await selectOpportunity(oppId);
      await loadQueue();
    } catch (err) {
      showToast(err.message, 'error');
      el.detailLoadingState.style.display = 'none';
      el.detailContent.style.display = 'flex';
    }
  }

  // --- Event Listeners Setup ---
  function setupEventListeners() {
    // Refresh & Health
    el.btnRefreshQueue.addEventListener('click', () => loadQueue());

    // Search Input
    el.searchInput.addEventListener('input', (e) => {
      state.filters.search = e.target.value;
      el.btnClearSearch.style.display = e.target.value ? 'block' : 'none';
      applyFilters();
    });

    el.btnClearSearch.addEventListener('click', () => {
      el.searchInput.value = '';
      state.filters.search = '';
      el.btnClearSearch.style.display = 'none';
      applyFilters();
    });

    // Filters
    el.filterState.addEventListener('change', (e) => {
      state.filters.state = e.target.value;
      loadQueue();
    });

    el.filterPriority.addEventListener('change', (e) => {
      state.filters.priority = e.target.value;
      applyFilters();
    });

    el.filterRecommendation.addEventListener('change', (e) => {
      state.filters.recommendation = e.target.value;
      applyFilters();
    });

    // Action Buttons
    el.btnActionApprove.addEventListener('click', () => {
      openDecisionModal('APPROVE', 'reviewed', 'REVIEWED / ACCEPTED');
    });

    el.btnActionReject.addEventListener('click', () => {
      openDecisionModal('REJECT', 'rejected', 'REJECTED / REJECTED');
    });

    el.btnActionHold.addEventListener('click', () => {
      openDecisionModal('HOLD', 'reviewed', 'QUEUED / DEFERRED');
    });

    el.btnActionDraftSubmit.addEventListener('click', () => {
      openSubmissionModal();
    });

    // Post-Application Action Buttons (Phase 3D)
    el.btnActionResponse.addEventListener('click', () => {
      openPostAppModal('RECRUITER RESPONSE', 'response_received', 'RESPONSE RECEIVED', {
        defaultReason: 'Recruiter responded to application'
      });
    });

    el.btnActionInterview.addEventListener('click', () => {
      openPostAppModal('INTERVIEW', 'interview', 'INTERVIEW STAGE', {
        defaultReason: 'Interview round scheduled / completed'
      });
    });

    el.btnActionOffer.addEventListener('click', () => {
      openPostAppModal('OFFER', 'offer', 'OFFER EXTENDED', {
        defaultReason: 'Formal offer received'
      });
    });

    el.btnActionWon.addEventListener('click', () => {
      openPostAppModal('WON / HIRED', 'won', 'WON / ACCEPTED', {
        defaultReason: 'Offer accepted; candidate hired'
      });
    });

    el.btnActionPostReject.addEventListener('click', () => {
      openPostAppModal('REJECTION', 'rejected', 'REJECTED / CLOSED', {
        defaultReason: 'Application or interview rejected by employer'
      });
    });

    el.btnActionWithdraw.addEventListener('click', () => {
      openPostAppModal('WITHDRAW', 'withdrawn', 'WITHDRAWN / CLOSED', {
        defaultReason: 'Candidate withdrew application'
      });
    });

    // Decision Dialog Buttons
    el.btnDialogConfirm.addEventListener('click', executeDecision);
    el.btnDialogCancel.addEventListener('click', closeDecisionModal);
    el.btnDialogClose.addEventListener('click', closeDecisionModal);

    // Submission Dialog Buttons
    if (el.btnTailorAI) {
      el.btnTailorAI.addEventListener('click', async () => {
        if (!state.selectedOpportunity) return;
        const oppId = state.selectedOpportunity.id;

        try {
          if (el.tailorLoading) el.tailorLoading.style.display = 'block';
          el.btnTailorAI.disabled = true;

          const artifact = await API.tailorOpportunity(oppId);

          let formatted = `=== TAILORED RESUME BULLETS ===
`;
          (artifact.tailored_bullets || []).forEach(b => {
            formatted += `? [${b.capability_name}] ${b.text}
  (Matches: ${b.evidence_value})
`;
          });

          if (artifact.cover_letter && artifact.cover_letter.full_text) {
            formatted += `
=== TAILORED COVER LETTER ===
${artifact.cover_letter.full_text}
`;
          }

          if (artifact.provenance_citations && artifact.provenance_citations.length > 0) {
            formatted += `
=== CITATIONS & PROVENANCE ===
` + artifact.provenance_citations.map(c => `? ${c}`).join('
') + '
';
          }

          el.subCustomNotes.value = formatted.trim();
          showToast('? Tailored application draft generated with AI!', 'success');
        } catch (err) {
          showToast(err.message, 'error');
        } finally {
          if (el.tailorLoading) el.tailorLoading.style.display = 'none';
          el.btnTailorAI.disabled = false;
        }
      });
    }

    el.btnSubDialogConfirm.addEventListener('click', executeSubmission);
    el.btnSubDialogCancel.addEventListener('click', closeSubmissionModal);
    el.btnSubDialogClose.addEventListener('click', closeSubmissionModal);

    // Post-App Dialog Buttons
    el.btnPostAppConfirm.addEventListener('click', executePostAppEvent);
    el.btnPostAppCancel.addEventListener('click', closePostAppModal);
    el.btnPostAppClose.addEventListener('click', closePostAppModal);

    // Pipeline Analytics Refresh
    if (el.btnRefreshAnalytics) {
      el.btnRefreshAnalytics.addEventListener('click', () => renderAnalyticsTab());
    }

    // Tab Switching
    el.tabBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        const tab = btn.dataset.tab;
        state.currentTab = tab;

        el.tabBtns.forEach(b => b.classList.remove('active'));
        el.tabPanes.forEach(p => p.classList.remove('active'));

        btn.classList.add('active');
        const targetPane = document.getElementById(`pane${tab.charAt(0).toUpperCase() + tab.slice(1)}`);
        if (targetPane) targetPane.classList.add('active');

        if (tab === 'analytics') {
          renderAnalyticsTab();
        }
      });
    });
  }

  // --- App Initialization ---
  async function init() {
    setupEventListeners();
    await updateHealthStatus();
    await loadQueue();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
