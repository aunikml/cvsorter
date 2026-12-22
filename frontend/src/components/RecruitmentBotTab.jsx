import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { keyframes } from '@emotion/react';
import {
  Alert,
  Box,
  Button,
  ButtonGroup,
  Checkbox,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  Drawer,
  Grid2 as Grid,
  IconButton,
  Paper,
  Stack,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material';
import SendOutlinedIcon from '@mui/icons-material/SendOutlined';
import AutoAwesomeOutlinedIcon from '@mui/icons-material/AutoAwesomeOutlined';
import AddCommentOutlinedIcon from '@mui/icons-material/AddCommentOutlined';
import CompareArrowsOutlinedIcon from '@mui/icons-material/CompareArrowsOutlined';
import TuneOutlinedIcon from '@mui/icons-material/TuneOutlined';
import RefreshOutlinedIcon from '@mui/icons-material/RefreshOutlined';
import HistoryOutlinedIcon from '@mui/icons-material/HistoryOutlined';
import LeaderboardOutlinedIcon from '@mui/icons-material/LeaderboardOutlined';
import CloseIcon from '@mui/icons-material/Close';
import PersonOutlineIcon from '@mui/icons-material/PersonOutline';
import OpenInNewOutlinedIcon from '@mui/icons-material/OpenInNewOutlined';

import CohortSummaryCard from './CohortSummaryCard';
import InlineCandidateResults from './InlineCandidateResults';
import CandidateCompareDialog from './CandidateCompareDialog';
import FormattedMarkdownText from './FormattedMarkdownText';
import { useAuth } from '../context/AuthContext';
import { recruitmentAiService } from '../services/api';

const LIMIT_OPTIONS = [10, 15, 20, 25, 30];

const WELCOME_CARDS = [
  {
    title: 'Pull Best 10 Candidates',
    prompt: 'Show me the best 10 candidates for this position.',
    subtitle: 'Rank workspace CVs against the active Job Description',
  },
  {
    title: 'Filter 5+ Years Experience',
    prompt: 'Only include candidates with at least five years of relevant experience.',
    subtitle: 'Narrow results using verified career history',
  },
  {
    title: 'Add Extra Skill Criterion',
    prompt: 'Find candidates with sales experience as well.',
    subtitle: 'Keep the JD baseline while prioritizing an added skill',
  },
  {
    title: 'Inspect Top Gaps',
    prompt: 'What qualifications are missing from the top candidates?',
    subtitle: 'Surface verification needs and key gaps across top picks',
  },
];

const QUICK_FOLLOWUPS = [
  'Show me 20 instead.',
  'Compare the top five.',
  'Prioritize international development experience.',
  'Go back to the original JD ranking.',
];

/* 2D interaction keyframes for the ranked roster */
const strengthFlag = keyframes`
  0% { background-size: 0% 100%; }
  100% { background-size: 100% 100%; }
`;

const shortlistPop = keyframes`
  0% { transform: scale(0.7); opacity: 0; }
  60% { transform: scale(1.12); opacity: 1; }
  100% { transform: scale(1); opacity: 1; }
`;

function summarizeResultSet(rs) {
  return {
    id: rs.id,
    search_session: rs.search_session,
    search_type: rs.search_type,
    label: rs.label,
    total_candidates_evaluated: rs.total_candidates_evaluated,
    result_limit: rs.result_limit,
    created_at: rs.created_at,
  };
}

const SEARCH_RESULT_INTENTS = new Set([
  'INITIAL_CANDIDATE_SEARCH',
  'ADDITIONAL_CRITERION_SEARCH',
  'MODIFY_SEARCH_CRITERIA',
  'REMOVE_SEARCH_CRITERIA',
  'CHANGE_RESULT_LIMIT',
  'REFINE_RANKING',
  'REPEAT_SEARCH',
  'RESET_SEARCH',
]);

function isSearchResultIntent(intent) {
  return SEARCH_RESULT_INTENTS.has(intent);
}

/** Resolve which result set belongs to an assistant message (legacy fallback: latest search message uses active set). */
function resolveMessageResultSetId(msg, isLatestSearchMessage, activeResultSetId) {
  const explicitId = msg?.structured_intent?.result_set_id;
  if (explicitId) return explicitId;
  if (
    msg?.role === 'assistant' &&
    isSearchResultIntent(msg?.structured_intent?.intent) &&
    isLatestSearchMessage
  ) {
    return activeResultSetId || null;
  }
  return null;
}

const NUMBERED_ITEM_RE = /^\s*\d+[.)]\s+/;

/**
 * Older search replies stored the full numbered candidate list in the assistant prose.
 * When the same message renders the interactive result block, drop the duplicate
 * enumerated candidate list so only one list is shown in the conversation.
 */
function stripCandidateListFromSearchMessage(content, resultSet) {
  const source = String(content || '');
  const rows = resultSet?.ranked_candidates || [];
  if (!source || !rows.length) return source;

  const candidateNames = rows
    .map((row) => String(row.candidate_name || '').trim().toLowerCase())
    .filter((name) => name.length >= 3);

  const lines = source.replace(/\r\n/g, '\n').split('\n');
  const isCandidateNumberedLine = (line) => {
    if (!NUMBERED_ITEM_RE.test(line)) return false;
    const lower = line.toLowerCase();
    if (candidateNames.some((name) => lower.includes(name))) return true;
    return /\(score:\s*\d/i.test(line);
  };

  const remove = new Array(lines.length).fill(false);
  let i = 0;
  while (i < lines.length) {
    if (!isCandidateNumberedLine(lines[i])) {
      i += 1;
      continue;
    }
    const blockStart = i;
    let j = i;
    // Consume the numbered candidate items plus their indented detail/bullet lines.
    while (j < lines.length) {
      const line = lines[j];
      if (NUMBERED_ITEM_RE.test(line)) {
        j += 1;
        continue;
      }
      if (/^\s+\S/.test(line) || /^\s*[-*•]\s+/.test(line)) {
        j += 1;
        continue;
      }
      if (!line.trim()) {
        let k = j + 1;
        while (k < lines.length && !lines[k].trim()) k += 1;
        if (
          k < lines.length &&
          (NUMBERED_ITEM_RE.test(lines[k]) ||
            /^\s+\S/.test(lines[k]) ||
            /^\s*[-*•]\s+/.test(lines[k]))
        ) {
          j = k;
          continue;
        }
      }
      break;
    }
    for (let k = blockStart; k < j; k += 1) remove[k] = true;

    // Remove the list-introducing paragraph immediately above the removed list.
    let p = blockStart - 1;
    while (p >= 0 && !lines[p].trim()) p -= 1;
    if (p >= 0 && /:\s*$/.test(lines[p].trim())) {
      let paraStart = p;
      while (paraStart > 0 && lines[paraStart - 1].trim()) paraStart -= 1;
      const paragraph = lines.slice(paraStart, p + 1).join(' ').toLowerCase();
      if (/(candidate|ranked|below|following|profile|shortlist|top\s+\d+)/.test(paragraph)) {
        for (let k = paraStart; k <= p; k += 1) remove[k] = true;
      }
    }
    i = j;
  }

  const kept = lines.filter((_, idx) => !remove[idx]);
  const cleaned = kept.join('\n').replace(/\n{3,}/g, '\n\n').trim();
  const paragraphs = cleaned
    .split(/\n+/)
    .map((part) => part.trim())
    .filter(Boolean)
    .filter(
      (line) => !/^(here (are|is) the (top|ranked|best)|below (are|is) the)/i.test(line)
    );
  const finalText = paragraphs.join('\n\n').trim();
  if (finalText) return finalText;

  return `I evaluated ${resultSet.total_candidates_evaluated} candidate(s) for ${
    resultSet.label || 'this search'
  } and ranked the top ${rows.length}. Click any candidate below to open their CV and JD fit.`;
}

export default function RecruitmentBotTab({ workspace }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const { can } = useAuth();
  const canQueryBot = can('cv:upload');

  const [cohortSummary, setCohortSummary] = useState(null);
  const [loadingCohort, setLoadingCohort] = useState(true);
  const [enrichingCohort, setEnrichingCohort] = useState(false);
  const [cohortExpanded, setCohortExpanded] = useState(true);

  const [jdAnalysis, setJdAnalysis] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [activeConv, setActiveConv] = useState(null);
  const [resultSets, setResultSets] = useState([]);
  const [activeResultSet, setActiveResultSet] = useState(null);

  const [messageInput, setMessageInput] = useState('');
  const [pendingUserText, setPendingUserText] = useState('');
  const [resultLimit, setResultLimit] = useState(10);
  const [sending, setSending] = useState(false);
  const [loadingInit, setLoadingInit] = useState(true);
  const [analyzingJd, setAnalyzingJd] = useState(false);
  const [error, setError] = useState('');

  // Panels & Drawers
  const [contextDrawerOpen, setContextDrawerOpen] = useState(false);
  const [resultsOpen, setResultsOpen] = useState(false);

  // Inline conversation CV results: cached result sets keyed by id
  const [resultSetCache, setResultSetCache] = useState({});

  // Criteria weight editor
  const [weightsOpen, setWeightsOpen] = useState(false);
  const [editableCriteria, setEditableCriteria] = useState([]);

  // Side-by-side comparison selection
  const [selectedCandidateIds, setSelectedCandidateIds] = useState([]);
  const [comparisonData, setComparisonData] = useState(null);

  const messagesEndRef = useRef(null);
  const convIdFromUrl = searchParams.get('conv');

  const loadConversationDetail = useCallback(
    async (convId, syncUrl = true) => {
      const [conv, sets] = await Promise.all([
        recruitmentAiService.getConversation(convId),
        recruitmentAiService.getConversationResults(convId),
      ]);
      setActiveConv(conv);
      setResultSets(sets);
      setActiveResultSet(conv.active_result_set_detail || null);
      if (conv.active_result_set_detail?.id) {
        setResultSetCache((prev) => ({
          ...prev,
          [conv.active_result_set_detail.id]: conv.active_result_set_detail,
        }));
      }
      const latestSession = (conv.search_sessions || [])[0];
      if (latestSession?.result_limit) {
        setResultLimit(latestSession.result_limit);
      }
      if ((conv.messages || []).length > 0) {
        setCohortExpanded(false);
      } else {
        setCohortExpanded(true);
      }
      setSelectedCandidateIds([]);
      if (syncUrl && searchParams.get('conv') !== convId) {
        setSearchParams({ conv: convId }, { replace: true });
      }
    },
    [searchParams, setSearchParams]
  );

  // Lazy-load result sets referenced by conversation messages that are not cached yet
  // (e.g. historic search turns after reload or switching conversations).
  useEffect(() => {
    const msgs = activeConv?.messages || [];
    let latestSearchMessageId = null;
    for (let i = msgs.length - 1; i >= 0; i -= 1) {
      if (msgs[i].role === 'assistant' && isSearchResultIntent(msgs[i].structured_intent?.intent)) {
        latestSearchMessageId = msgs[i].id;
        break;
      }
    }
    const neededIds = new Set();
    msgs.forEach((msg) => {
      if (msg.role !== 'assistant') return;
      const rsId = resolveMessageResultSetId(
        msg,
        msg.id === latestSearchMessageId,
        activeResultSet?.id
      );
      if (rsId && !resultSetCache[rsId]) neededIds.add(rsId);
    });
    if (!neededIds.size) return undefined;

    let cancelled = false;
    Promise.all(
      [...neededIds].map(async (rsId) => {
        try {
          const data = await recruitmentAiService.getResultSet(rsId);
          return [rsId, data];
        } catch (err) {
          return null;
        }
      })
    ).then((entries) => {
      if (cancelled) return;
      const loaded = entries.filter(Boolean);
      if (!loaded.length) return;
      setResultSetCache((prev) => {
        const next = { ...prev };
        loaded.forEach(([rsId, data]) => {
          next[rsId] = data;
        });
        return next;
      });
    });
    return () => {
      cancelled = true;
    };
  }, [activeConv?.messages, activeResultSet?.id, resultSetCache]);

  const loadCohort = useCallback(async () => {
    setLoadingCohort(true);
    try {
      const summary = await recruitmentAiService.getCohortSummary(workspace.id);
      setCohortSummary(summary);
    } catch (err) {
      // Non-fatal; keep bot usable even if cohort fails
      setCohortSummary(null);
    } finally {
      setLoadingCohort(false);
    }
  }, [workspace.id]);

  const initWorkspaceBot = useCallback(async () => {
    setLoadingInit(true);
    setError('');
    try {
      const [jd, convList] = await Promise.all([
        recruitmentAiService.getJDAnalysis(workspace.id),
        recruitmentAiService.listConversations(workspace.id),
      ]);
      setJdAnalysis(jd);
      setEditableCriteria(jd.evaluation_criteria || []);
      setConversations(convList);

      if (convList.length > 0) {
        const preferred = convList.find((c) => c.id === convIdFromUrl) || convList[0];
        await loadConversationDetail(preferred.id, true);
      } else if (canQueryBot) {
        const created = await recruitmentAiService.createConversation(
          workspace.id,
          `${workspace.job_title} Screening`
        );
        setConversations([created]);
        setActiveConv(created);
        setResultSets([]);
        setActiveResultSet(null);
        setResultSetCache({});
        setCohortExpanded(true);
        setSearchParams({ conv: created.id }, { replace: true });
      }
    } catch (err) {
      setError(err?.response?.data?.detail || 'Unable to initialize Recruitment AI Assistant.');
    } finally {
      setLoadingInit(false);
    }
  }, [
    workspace.id,
    workspace.job_title,
    canQueryBot,
    convIdFromUrl,
    loadConversationDetail,
    setSearchParams,
  ]);

  useEffect(() => {
    initWorkspaceBot();
    loadCohort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspace.id]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [activeConv?.messages?.length, pendingUserText, sending]);

  const handleEnrichCohort = async () => {
    if (!canQueryBot || enrichingCohort) return;
    setEnrichingCohort(true);
    setError('');
    try {
      const enriched = await recruitmentAiService.enrichCohortSummary(workspace.id);
      setCohortSummary(enriched);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to enrich cohort summary with Gemini.');
    } finally {
      setEnrichingCohort(false);
    }
  };

  const handleNewConversation = async () => {
    if (!canQueryBot) return;
    setError('');
    try {
      const created = await recruitmentAiService.createConversation(
        workspace.id,
        `Search #${conversations.length + 1}`
      );
      // The create response is already a full conversation payload; update state
      // locally instead of re-fetching the conversation list and detail.
      setConversations((prev) => [created, ...prev]);
      setActiveConv(created);
      setResultSets([]);
      setActiveResultSet(created.active_result_set_detail || null);
      setResultSetCache({});
      setResultLimit(created.search_sessions?.[0]?.result_limit || 10);
      setSelectedCandidateIds([]);
      setCohortExpanded(true);
      setContextDrawerOpen(false);
      setSearchParams({ conv: created.id }, { replace: true });
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to start new conversation.');
    }
  };

  const handleSendMessage = async (textOverride = null, explicitLimit = null) => {
    const text = (textOverride !== null ? textOverride : messageInput).trim();
    if (!text || !activeConv || sending) return;
    const convId = activeConv.id;
    setSending(true);
    setPendingUserText(text);
    setCohortExpanded(false);
    if (textOverride === null) setMessageInput('');
    setError('');
    try {
      const resp = await recruitmentAiService.postMessage(convId, text, explicitLimit);
      if (resp.comparison) {
        setComparisonData({
          candidates: resp.comparison,
          summary: resp.assistant_message?.content,
        });
      }
      const rs = resp.result_set || null;
      // The POST response already carries both persisted messages and (when a
      // search ran) the full result set; merge them locally instead of re-fetching.
      setActiveConv((prev) => {
        if (!prev || prev.id !== convId) return prev;
        const nextMessages = [
          ...(prev.messages || []),
          resp.user_message,
          resp.assistant_message,
        ].filter(Boolean);
        let nextSearchSessions = prev.search_sessions || [];
        if (rs?.search_session) {
          const existing = nextSearchSessions.find((s) => s.id === rs.search_session);
          const updatedSession = {
            ...(existing || {}),
            id: rs.search_session,
            result_limit: rs.result_limit,
            result_set_id: rs.id,
          };
          nextSearchSessions = [
            updatedSession,
            ...nextSearchSessions.filter((s) => s.id !== rs.search_session),
          ];
        }
        return {
          ...prev,
          messages: nextMessages,
          search_sessions: nextSearchSessions,
          active_result_set: rs?.id || prev.active_result_set,
          active_result_set_detail: rs || prev.active_result_set_detail,
          updated_at: new Date().toISOString(),
        };
      });
      if (rs) {
        setActiveResultSet(rs);
        setResultSetCache((prev) => ({ ...prev, [rs.id]: rs }));
        setResultLimit(rs.result_limit || resultLimit);
        setResultSets((prev) => [
          summarizeResultSet(rs),
          ...prev.filter((item) => item.id !== rs.id),
        ]);
      }
      setSelectedCandidateIds([]);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Assistant request failed.');
    } finally {
      setPendingUserText('');
      setSending(false);
    }
  };

  const handlePullBest = async (newLimit) => {
    setResultLimit(newLimit);
    if (!canQueryBot || sending) return;
    const latestSession = (activeConv?.search_sessions || [])[0];
    if (!latestSession) {
      await handleSendMessage(
        `Show me the best ${newLimit} candidates for this position.`,
        newLimit
      );
      return;
    }
    setSending(true);
    setCohortExpanded(false);
    setError('');
    try {
      const updated = await recruitmentAiService.updateSearchSession(latestSession.id, {
        result_limit: newLimit,
      });
      const rs = updated.result_set;
      setActiveResultSet(rs);
      setResultLimit(rs?.result_limit || newLimit);
      if (rs) {
        setResultSetCache((prev) => ({ ...prev, [rs.id]: rs }));
        setResultSets((prev) => [
          summarizeResultSet(rs),
          ...prev.filter((item) => item.id !== rs.id),
        ]);
        setActiveConv((prev) => {
          if (!prev) return prev;
          const sessions = (prev.search_sessions || []).map((s) =>
            s.id === latestSession.id
              ? updated.search_session || { ...s, result_limit: rs.result_limit, result_set_id: rs.id }
              : s
          );
          // Point the latest search turn's inline result block at the refreshed result set.
          const messages = [...(prev.messages || [])];
          for (let i = messages.length - 1; i >= 0; i -= 1) {
            const msg = messages[i];
            if (msg.role === 'assistant' && isSearchResultIntent(msg.structured_intent?.intent)) {
              messages[i] = {
                ...msg,
                structured_intent: {
                  ...(msg.structured_intent || {}),
                  result_set_id: rs.id,
                  result_set_label: rs.label,
                },
              };
              break;
            }
          }
          return {
            ...prev,
            messages,
            search_sessions: sessions,
            active_result_set: rs.id,
            active_result_set_detail: rs,
            updated_at: new Date().toISOString(),
          };
        });
      }
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to pull candidates.');
    } finally {
      setSending(false);
    }
  };

  const handleSaveWeights = async () => {
    const total = editableCriteria.reduce((acc, c) => acc + Number(c.weight || 0), 0);
    if (total !== 100) {
      setError(`Criterion weights must sum to 100 (currently ${total}).`);
      return;
    }
    setAnalyzingJd(true);
    setError('');
    try {
      const updated = await recruitmentAiService.analyzeJD(workspace.id, {
        evaluation_criteria: editableCriteria,
      });
      setJdAnalysis(updated);
      setWeightsOpen(false);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to update weights.');
    } finally {
      setAnalyzingJd(false);
    }
  };

  const handleCompareSelected = async () => {
    if (selectedCandidateIds.length < 2) return;
    setSending(true);
    setError('');
    try {
      const data = await recruitmentAiService.compareCandidates(
        selectedCandidateIds,
        activeResultSet?.id,
        workspace.id
      );
      setComparisonData(data);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Comparison failed.');
    } finally {
      setSending(false);
    }
  };

  if (loadingInit) {
    return (
      <Box
        sx={{
          height: '100%',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 1.5,
        }}
      >
        <CircularProgress />
        <Typography variant="body2" color="text.secondary">
          Preparing AI Sorter Assistant...
        </Typography>
      </Box>
    );
  }

  const messages = activeConv?.messages || [];
  let lastSearchMessageId = null;
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (messages[i].role === 'assistant' && isSearchResultIntent(messages[i].structured_intent?.intent)) {
      lastSearchMessageId = messages[i].id;
      break;
    }
  }
  const rankedCandidates = activeResultSet?.ranked_candidates || [];
  const totalWeight = editableCriteria.reduce((acc, c) => acc + Number(c.weight || 0), 0);

  return (
    <Box
      sx={{
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        overflow: 'hidden',
        backgroundColor: '#F8FAFC',
      }}
    >
      {/* FULL-PAGE TOP CONVERSATION HEADER BAR */}
      <Box
        sx={{
          px: { xs: 2, sm: 3 },
          py: 1.25,
          backgroundColor: '#FFFFFF',
          borderBottom: '1px solid #E2E8F0',
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 1.5,
          flexShrink: 0,
        }}
      >
        <Stack direction="row" spacing={1.25} alignItems="center" sx={{ minWidth: 0 }}>
          <Button
            size="small"
            variant="outlined"
            startIcon={<HistoryOutlinedIcon fontSize="small" />}
            onClick={() => setContextDrawerOpen(true)}
          >
            History & JD
          </Button>
          <Stack direction="row" spacing={1} alignItems="center" sx={{ minWidth: 0 }}>
            <AutoAwesomeOutlinedIcon fontSize="small" color="primary" />
            <Typography variant="subtitle1" sx={{ fontWeight: 700 }} noWrap>
              {activeConv?.title || 'AI Sorter Bot'}
            </Typography>
          </Stack>
        </Stack>

        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
          {canQueryBot && (
            <Stack direction="row" spacing={0.75} alignItems="center">
              <Typography
                variant="caption"
                color="text.secondary"
                sx={{ fontWeight: 600, display: { xs: 'none', md: 'inline' } }}
              >
                Pull Best:
              </Typography>
              <ButtonGroup size="small" variant="outlined" disabled={sending}>
                {LIMIT_OPTIONS.map((val) => (
                  <Button
                    key={val}
                    variant={
                      resultLimit === val && rankedCandidates.length > 0
                        ? 'contained'
                        : 'outlined'
                    }
                    onClick={() => handlePullBest(val)}
                    sx={{ px: 1.25, minWidth: 38, fontWeight: 600 }}
                  >
                    {val}
                  </Button>
                ))}
              </ButtonGroup>
            </Stack>
          )}

          {canQueryBot && (
            <Button
              size="small"
              variant="text"
              startIcon={<AddCommentOutlinedIcon fontSize="small" />}
              onClick={handleNewConversation}
            >
              New Chat
            </Button>
          )}

          {rankedCandidates.length > 0 && (
            <Button
              size="small"
              variant={resultsOpen ? 'contained' : 'outlined'}
              startIcon={<LeaderboardOutlinedIcon fontSize="small" />}
              onClick={() => setResultsOpen((prev) => !prev)}
            >
              Roster ({rankedCandidates.length})
            </Button>
          )}
        </Stack>
      </Box>

      {error && (
        <Alert
          severity="error"
          onClose={() => setError('')}
          sx={{ borderRadius: 0, flexShrink: 0 }}
        >
          {error}
        </Alert>
      )}

      {/* MAIN FULL-HEIGHT SPLIT AREA: CONVERSATION STREAM | OPTIONAL RANKED ROSTER */}
      <Box sx={{ flex: 1, minHeight: 0, display: 'flex', overflow: 'hidden' }}>
        {/* CONVERSATIONAL STREAM COLUMN */}
        <Box
          sx={{
            flex: 1,
            minWidth: 0,
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden',
          }}
        >
          <Box sx={{ flex: 1, overflowY: 'auto', px: { xs: 2, sm: 3.5 }, py: 2.5 }}>
            <Stack spacing={2.5} sx={{ maxWidth: 960, mx: 'auto' }}>
              {/* AGGREGATED WORKSPACE CV COHORT BRIEFING ON LOAD */}
              <CohortSummaryCard
                summary={cohortSummary}
                loading={loadingCohort}
                enriching={enrichingCohort}
                expanded={cohortExpanded}
                canEnrich={canQueryBot}
                onToggleExpand={() => setCohortExpanded((prev) => !prev)}
                onEnrichWithAI={handleEnrichCohort}
                onQueryPrompt={(promptText) => canQueryBot && handleSendMessage(promptText)}
              />

              {messages.length === 0 && !pendingUserText ? (
                <Box sx={{ pt: 1 }}>
                  <Typography variant="h5" sx={{ fontWeight: 700, mb: 0.5 }}>
                    Start sorting CVs for {workspace.job_title}
                  </Typography>
                  <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                    Pick a quick action below, select Best 10–30 above, or ask naturally in the chat bar. Ranked candidates appear right in the conversation — click any candidate to open their interactive CV page and see how their experience & education fit the JD.
                  </Typography>

                  <Grid container spacing={2}>
                    {WELCOME_CARDS.map((card) => (
                      <Grid size={{ xs: 12, sm: 6 }} key={card.title}>
                        <Paper
                          onClick={() => canQueryBot && handleSendMessage(card.prompt)}
                          sx={{
                            p: 2,
                            height: '100%',
                            cursor: canQueryBot ? 'pointer' : 'default',
                            border: '1px solid #E2E8F0',
                            transition: 'all 0.15s ease',
                            '&:hover': canQueryBot
                              ? {
                                  borderColor: 'primary.main',
                                  backgroundColor: '#FFFFFF',
                                  boxShadow: '0 4px 14px rgba(15, 23, 42, 0.06)',
                                }
                              : undefined,
                          }}
                        >
                          <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 0.5 }}>
                            {card.title}
                          </Typography>
                          <Typography variant="caption" color="text.secondary" display="block">
                            {card.subtitle}
                          </Typography>
                        </Paper>
                      </Grid>
                    ))}
                  </Grid>
                </Box>
              ) : (
                <Stack spacing={2.25}>
                  {messages.map((msg) => {
                    const isUser = msg.role === 'user';
                    const inlineResultSetId = isUser
                      ? null
                      : resolveMessageResultSetId(
                          msg,
                          msg.id === lastSearchMessageId,
                          activeResultSet?.id
                        );
                    const inlineResultSet = inlineResultSetId
                      ? resultSetCache[inlineResultSetId]
                      : null;
                    const messageContent =
                      !isUser && inlineResultSet?.ranked_candidates?.length > 0
                        ? stripCandidateListFromSearchMessage(msg.content, inlineResultSet)
                        : msg.content;
                    return (
                      <motion.div
                        key={msg.id}
                        initial={{ opacity: 0, y: 6 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.18 }}
                      >
                        <Stack spacing={1.25}>
                        <Stack
                          direction="row"
                          spacing={1.5}
                          justifyContent={isUser ? 'flex-end' : 'flex-start'}
                          alignItems="flex-start"
                        >
                          {!isUser && (
                            <Box
                              sx={{
                                width: 32,
                                height: 32,
                                borderRadius: 2,
                                flexShrink: 0,
                                backgroundColor: 'primary.main',
                                color: '#FFFFFF',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                mt: 0.25,
                              }}
                            >
                              <AutoAwesomeOutlinedIcon sx={{ fontSize: 18 }} />
                            </Box>
                          )}

                          <Paper
                            elevation={0}
                            sx={{
                              maxWidth: isUser ? '78%' : '90%',
                              px: 2.25,
                              py: 1.75,
                              borderRadius: 3,
                              backgroundColor: isUser ? 'primary.main' : '#FFFFFF',
                              color: isUser ? '#FFFFFF' : 'text.primary',
                              border: isUser ? 'none' : '1px solid #E2E8F0',
                            }}
                          >
                            {isUser ? (
                              <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', color: 'inherit' }}>
                                {msg.content}
                              </Typography>
                            ) : (
                              <Stack spacing={1.25}>
                                <FormattedMarkdownText content={messageContent} />
                                {(msg.structured_intent?.intent || msg.token_usage?.total_tokens) && (
                                  <Stack direction="row" spacing={1} flexWrap="wrap" alignItems="center">
                                    {msg.structured_intent?.intent && (
                                      <Chip
                                        size="small"
                                        variant="outlined"
                                        label={msg.structured_intent.intent.replaceAll('_', ' ')}
                                        sx={{ fontSize: '0.68rem', height: 22 }}
                                      />
                                    )}
                                    {msg.token_usage?.total_tokens > 0 && (
                                      <Typography variant="caption" color="text.secondary">
                                        {msg.token_usage.total_tokens} tokens
                                      </Typography>
                                    )}
                                  </Stack>
                                )}
                              </Stack>
                            )}
                          </Paper>

                          {isUser && (
                            <Box
                              sx={{
                                width: 32,
                                height: 32,
                                borderRadius: 2,
                                flexShrink: 0,
                                backgroundColor: '#E2E8F0',
                                color: 'text.primary',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                mt: 0.25,
                              }}
                            >
                              <PersonOutlineIcon sx={{ fontSize: 18 }} />
                            </Box>
                          )}
                        </Stack>

                          {/* INLINE RESULT BLOCK: clickable ranked candidates linking to the CV page */}
                          {!isUser && inlineResultSet?.ranked_candidates?.length > 0 && (
                            <Box sx={{ pl: { xs: 0, sm: '44px' } }}>
                              <InlineCandidateResults
                                resultSet={inlineResultSet}
                                workspaceId={workspace.id}
                                backConvId={activeConv?.id}
                              />
                            </Box>
                          )}
                        </Stack>
                      </motion.div>
                    );
                  })}

                  {pendingUserText && (
                    <Stack direction="row" spacing={1.5} justifyContent="flex-end" alignItems="flex-start">
                      <Paper
                        elevation={0}
                        sx={{
                          maxWidth: '78%',
                          px: 2.25,
                          py: 1.5,
                          borderRadius: 3,
                          backgroundColor: 'primary.main',
                          color: '#FFFFFF',
                        }}
                      >
                        <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', color: 'inherit' }}>
                          {pendingUserText}
                        </Typography>
                      </Paper>
                    </Stack>
                  )}

                  {sending && (
                    <Stack direction="row" spacing={1.5} alignItems="center">
                      <Box
                        sx={{
                          width: 32,
                          height: 32,
                          borderRadius: 2,
                          backgroundColor: 'primary.main',
                          color: '#FFFFFF',
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                        }}
                      >
                        <CircularProgress size={16} color="inherit" />
                      </Box>
                      <Paper
                        elevation={0}
                        sx={{
                          px: 2.25,
                          py: 1.5,
                          borderRadius: 3,
                          border: '1px solid #E2E8F0',
                          backgroundColor: '#FFFFFF',
                        }}
                      >
                        <Typography variant="body2" color="text.secondary">
                          Searching and evaluating candidate CVs against your criteria...
                        </Typography>
                      </Paper>
                    </Stack>
                  )}
                </Stack>
              )}

              <div ref={messagesEndRef} />
            </Stack>
          </Box>

          {/* STICKY BOTTOM MESSAGE COMPOSER */}
          {canQueryBot && (
            <Box
              sx={{
                backgroundColor: '#FFFFFF',
                borderTop: '1px solid #E2E8F0',
                px: { xs: 2, sm: 3.5 },
                py: 1.75,
                flexShrink: 0,
              }}
            >
              <Stack spacing={1.25} sx={{ maxWidth: 960, mx: 'auto' }}>
                {messages.length > 0 && (
                  <Stack direction="row" spacing={0.75} sx={{ overflowX: 'auto', pb: 0.25 }}>
                    {QUICK_FOLLOWUPS.map((prompt) => (
                      <Chip
                        key={prompt}
                        size="small"
                        label={prompt}
                        variant="outlined"
                        clickable
                        disabled={sending}
                        onClick={() => handleSendMessage(prompt)}
                        sx={{ flexShrink: 0 }}
                      />
                    ))}
                  </Stack>
                )}

                <Stack direction="row" spacing={1.25} alignItems="flex-end">
                  <TextField
                    fullWidth
                    multiline
                    maxRows={4}
                    size="small"
                    placeholder="Ask the AI Sorter Bot (e.g., 'Pull best 15 candidates', 'Add NGO programme experience', 'Compare top 3')..."
                    value={messageInput}
                    disabled={sending}
                    onChange={(e) => setMessageInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        handleSendMessage();
                      }
                    }}
                    sx={{
                      '& .MuiOutlinedInput-root': {
                        borderRadius: 3,
                        backgroundColor: '#F8FAFC',
                      },
                    }}
                  />
                  <Button
                    variant="contained"
                    disabled={!messageInput.trim() || sending}
                    onClick={() => handleSendMessage()}
                    endIcon={<SendOutlinedIcon />}
                    sx={{ height: 40, px: 2.5, borderRadius: 3, flexShrink: 0 }}
                  >
                    Send
                  </Button>
                </Stack>
              </Stack>
            </Box>
          )}
        </Box>

        {/* COLLAPSIBLE RIGHT ROSTER: NAME, RANK & SCORE, STRONG POINTS, WEAK POINTS */}
        {resultsOpen && rankedCandidates.length > 0 && (
          <Box
            sx={{
              width: { xs: '100%', md: 430, lg: 470 },
              borderLeft: '1px solid #E2E8F0',
              backgroundColor: '#FFFFFF',
              display: 'flex',
              flexDirection: 'column',
              overflow: 'hidden',
              flexShrink: 0,
            }}
          >
            <Box
              sx={{
                px: 2.25,
                py: 1.5,
                borderBottom: '1px solid #E2E8F0',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 1,
              }}
            >
              <Box sx={{ minWidth: 0 }}>
                <Typography variant="subtitle1" sx={{ fontWeight: 700 }} noWrap>
                  {activeResultSet?.label || 'Ranked Candidates'}
                </Typography>
                <Typography variant="caption" color="text.secondary" display="block">
                  Top {rankedCandidates.length} of {activeResultSet.total_candidates_evaluated}{' '}
                  evaluated • Click any candidate to open their CV page
                </Typography>
              </Box>
              <Stack direction="row" spacing={0.5} alignItems="center">
                {selectedCandidateIds.length >= 2 && (
                  <Button
                    size="small"
                    variant="contained"
                    color="secondary"
                    startIcon={<CompareArrowsOutlinedIcon />}
                    onClick={handleCompareSelected}
                  >
                    Compare ({selectedCandidateIds.length})
                  </Button>
                )}
                <IconButton size="small" onClick={() => setResultsOpen(false)}>
                  <CloseIcon fontSize="small" />
                </IconButton>
              </Stack>
            </Box>

            <Box sx={{ flex: 1, overflowY: 'auto', p: 2 }}>
              <Stack spacing={1.5}>
                {rankedCandidates.map((row, rowIndex) => {
                  const checked = selectedCandidateIds.includes(row.candidate);
                  const cardDelay = Math.min(rowIndex * 0.05, 0.4);
                  const cvParams = new URLSearchParams();
                  if (activeResultSet?.id) cvParams.set('result_set_id', activeResultSet.id);
                  if (activeConv?.id) cvParams.set('conv', activeConv.id);
                  const cvQuery = cvParams.toString();
                  const cvPageUrl = `/workspaces/${workspace.id}/bot/cv/${row.candidate}${cvQuery ? `?${cvQuery}` : ''}`;
                  return (
                    <motion.div
                      key={`${activeResultSet?.id || 'rs'}-${row.id}`}
                      initial={{ opacity: 0, x: 18 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ duration: 0.28, delay: cardDelay, ease: 'easeOut' }}
                    >
                    <Paper
                      variant="outlined"
                      onClick={() => navigate(cvPageUrl)}
                      sx={{
                        p: 1.75,
                        borderRadius: 2.5,
                        cursor: 'pointer',
                        borderColor: checked ? 'primary.main' : '#E2E8F0',
                        borderWidth: 1,
                        backgroundColor: checked ? 'rgba(30, 58, 95, 0.03)' : '#FFFFFF',
                        transition: 'all 0.15s ease',
                        '&:hover': {
                          borderColor: 'primary.main',
                          boxShadow: '0 4px 12px rgba(15, 23, 42, 0.06)',
                        },
                      }}
                    >
                      <Stack direction="row" justifyContent="space-between" alignItems="flex-start" spacing={1}>
                        <Stack direction="row" spacing={1} alignItems="center" sx={{ minWidth: 0 }}>
                          <Checkbox
                            size="small"
                            sx={{ p: 0.25 }}
                            checked={checked}
                            onClick={(e) => e.stopPropagation()}
                            onChange={(e) => {
                              if (e.target.checked) {
                                if (selectedCandidateIds.length < 5) {
                                  setSelectedCandidateIds([...selectedCandidateIds, row.candidate]);
                                }
                              } else {
                                setSelectedCandidateIds(
                                  selectedCandidateIds.filter((id) => id !== row.candidate)
                                );
                              }
                            }}
                          />
                          <Typography variant="subtitle2" sx={{ fontWeight: 800, color: 'primary.main' }}>
                            #{row.rank}
                          </Typography>
                          <Typography variant="subtitle2" sx={{ fontWeight: 700 }} noWrap>
                            {row.candidate_name}
                          </Typography>
                          {row.candidate_status === 'shortlisted' && (
                            <Chip
                              size="small"
                              label="Shortlisted"
                              color="success"
                              sx={{
                                height: 20,
                                fontWeight: 700,
                                animation: `${shortlistPop} 0.45s ease-out both`,
                              }}
                            />
                          )}
                        </Stack>

                        <Chip
                          size="small"
                          label={`${row.overall_score}/100`}
                          color={Number(row.overall_score) >= 75 ? 'success' : 'primary'}
                          sx={{ fontWeight: 700, flexShrink: 0 }}
                        />
                      </Stack>

                      {/* Strong Points */}
                      <Box sx={{ mt: 1.25, pl: 3.5 }}>
                        <Typography
                          variant="caption"
                          sx={{ fontWeight: 700, color: 'success.dark', display: 'block', mb: 0.25 }}
                        >
                          Strong Points
                        </Typography>
                        {(row.strengths || []).length > 0 ? (
                          row.strengths.slice(0, 3).map((s, idx) => (
                            <Typography
                              key={idx}
                              variant="caption"
                              color="success.main"
                              display="block"
                              sx={{
                                width: 'fit-content',
                                px: 0.4,
                                mx: -0.4,
                                borderRadius: 0.75,
                                backgroundImage:
                                  'linear-gradient(90deg, rgba(134, 239, 172, 0.55) 0%, rgba(134, 239, 172, 0.1) 100%)',
                                backgroundRepeat: 'no-repeat',
                                backgroundSize: '0% 100%',
                                animation: `${strengthFlag} 0.55s ease-out forwards`,
                                animationDelay: `${cardDelay + 0.18 + idx * 0.12}s`,
                              }}
                            >
                              + {s}
                            </Typography>
                          ))
                        ) : (
                          <Typography variant="caption" color="text.secondary" display="block">
                            Relevant CV alignment identified
                          </Typography>
                        )}
                      </Box>

                      {/* Weak Points */}
                      <Box sx={{ mt: 1, pl: 3.5 }}>
                        <Typography
                          variant="caption"
                          sx={{ fontWeight: 700, color: 'warning.dark', display: 'block', mb: 0.25 }}
                        >
                          Weak Points
                        </Typography>
                        {(row.gaps || []).length > 0 ? (
                          row.gaps.slice(0, 2).map((g, idx) => (
                            <Typography key={idx} variant="caption" color="warning.main" display="block">
                              - {g}
                            </Typography>
                          ))
                        ) : (
                          <Typography variant="caption" color="text.secondary" display="block">
                            No major gaps flagged
                          </Typography>
                        )}
                      </Box>

                      <Stack
                        direction="row"
                        justifyContent="flex-end"
                        alignItems="center"
                        sx={{ mt: 1 }}
                      >
                        <Typography
                          variant="caption"
                          color="primary.main"
                          sx={{ fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: 0.5 }}
                        >
                          Inspect CV & JD Fit <OpenInNewOutlinedIcon sx={{ fontSize: 13 }} />
                        </Typography>
                      </Stack>
                    </Paper>
                    </motion.div>
                  );
                })}
              </Stack>
            </Box>
          </Box>
        )}
      </Box>

      {/* SLIDE-OVER DRAWER: CONVERSATIONS, SAVED RESULT SETS & JD FRAMEWORK */}
      <Drawer
        anchor="right"
        open={contextDrawerOpen}
        onClose={() => setContextDrawerOpen(false)}
        PaperProps={{ sx: { width: { xs: '100%', sm: 380 }, p: 2.5 } }}
      >
        <Stack spacing={2.5}>
          <Stack direction="row" justifyContent="space-between" alignItems="center">
            <Typography variant="h6">Sessions & JD Criteria</Typography>
            <IconButton size="small" onClick={() => setContextDrawerOpen(false)}>
              <CloseIcon fontSize="small" />
            </IconButton>
          </Stack>

          <Box>
            <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
              <Typography variant="subtitle2">Conversations</Typography>
              {canQueryBot && (
                <Button
                  size="small"
                  variant="outlined"
                  startIcon={<AddCommentOutlinedIcon />}
                  onClick={handleNewConversation}
                >
                  New Chat
                </Button>
              )}
            </Stack>
            <Stack spacing={0.75}>
              {conversations.map((conv) => (
                <Button
                  key={conv.id}
                  variant={activeConv?.id === conv.id ? 'contained' : 'text'}
                  size="small"
                  onClick={async () => {
                    await loadConversationDetail(conv.id, true);
                    setContextDrawerOpen(false);
                  }}
                  sx={{ justifyContent: 'space-between', textAlign: 'left' }}
                >
                  <span>{conv.title}</span>
                  <Typography variant="caption" sx={{ opacity: 0.8 }}>
                    {new Date(conv.updated_at).toLocaleDateString()}
                  </Typography>
                </Button>
              ))}
            </Stack>
          </Box>

          {resultSets.length > 0 && (
            <>
              <Divider />
              <Box>
                <Typography variant="subtitle2" sx={{ mb: 1 }}>
                  Saved Result Sets
                </Typography>
                <Stack spacing={0.75}>
                  {resultSets.map((rs) => (
                    <Button
                      key={rs.id}
                      size="small"
                      variant={activeResultSet?.id === rs.id ? 'outlined' : 'text'}
                      onClick={async () => {
                        const detail = await recruitmentAiService.getResultSet(rs.id);
                        setActiveResultSet(detail);
                        setResultLimit(detail.result_limit);
                        setResultsOpen(true);
                        setContextDrawerOpen(false);
                      }}
                      sx={{ justifyContent: 'space-between', textAlign: 'left' }}
                    >
                      <span>{rs.label}</span>
                      <Chip size="small" label={`Top ${rs.result_limit}`} />
                    </Button>
                  ))}
                </Stack>
              </Box>
            </>
          )}

          <Divider />

          <Box>
            <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
              <Typography variant="subtitle2">Job Description Framework</Typography>
              <Stack direction="row" spacing={0.5}>
                {canQueryBot && (
                  <Tooltip title="Re-analyze JD with Gemini Flash">
                    <IconButton
                      size="small"
                      disabled={analyzingJd}
                      onClick={async () => {
                        setAnalyzingJd(true);
                        try {
                          const fresh = await recruitmentAiService.analyzeJD(workspace.id, {
                            force: true,
                          });
                          setJdAnalysis(fresh);
                          setEditableCriteria(fresh.evaluation_criteria || []);
                        } finally {
                          setAnalyzingJd(false);
                        }
                      }}
                    >
                      <RefreshOutlinedIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                )}
                {canQueryBot && (
                  <Button
                    size="small"
                    startIcon={<TuneOutlinedIcon />}
                    onClick={() => {
                      setEditableCriteria(jdAnalysis?.evaluation_criteria || []);
                      setWeightsOpen(true);
                    }}
                  >
                    Adjust
                  </Button>
                )}
              </Stack>
            </Stack>

            <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1.5 }}>
              {jdAnalysis?.analyzed_data?.role_summary ||
                (workspace.expanded_job_description || workspace.job_description)?.slice(0, 260) ||
                `${workspace.job_title} (${workspace.department})`}
            </Typography>

            <Stack spacing={0.75}>
              {(jdAnalysis?.evaluation_criteria || []).map((c, idx) => (
                <Stack
                  key={`${c.criterion}-${idx}`}
                  direction="row"
                  justifyContent="space-between"
                  alignItems="center"
                >
                  <Typography variant="caption">{c.criterion}</Typography>
                  <Chip size="small" label={`${c.weight}%`} variant="outlined" />
                </Stack>
              ))}
            </Stack>
          </Box>
        </Stack>
      </Drawer>

      {/* Adjust Evaluation Weights Dialog */}
      <Dialog open={weightsOpen} onClose={() => setWeightsOpen(false)} fullWidth maxWidth="sm">
        <DialogTitle>Adjust Evaluation Criteria Weights</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <Alert severity={totalWeight === 100 ? 'info' : 'warning'}>
              Total Weight: <strong>{totalWeight}%</strong> (must equal 100%)
            </Alert>
            {editableCriteria.map((c, idx) => (
              <Stack key={idx} direction="row" spacing={2} alignItems="center">
                <TextField
                  size="small"
                  label="Criterion"
                  value={c.criterion}
                  onChange={(e) => {
                    const copy = [...editableCriteria];
                    copy[idx] = { ...copy[idx], criterion: e.target.value };
                    setEditableCriteria(copy);
                  }}
                  fullWidth
                />
                <TextField
                  size="small"
                  label="Weight %"
                  type="number"
                  value={c.weight}
                  onChange={(e) => {
                    const copy = [...editableCriteria];
                    copy[idx] = { ...copy[idx], weight: Number(e.target.value) };
                    setEditableCriteria(copy);
                  }}
                  sx={{ width: 110 }}
                />
              </Stack>
            ))}
          </Stack>
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2.5 }}>
          <Button onClick={() => setWeightsOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            disabled={totalWeight !== 100 || analyzingJd}
            onClick={handleSaveWeights}
          >
            Save Weights
          </Button>
        </DialogActions>
      </Dialog>

      <CandidateCompareDialog
        open={Boolean(comparisonData)}
        onClose={() => setComparisonData(null)}
        comparison={comparisonData}
      />
    </Box>
  );
}
