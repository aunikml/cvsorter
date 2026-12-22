import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { keyframes } from '@emotion/react';
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Divider,
  InputAdornment,
  Paper,
  Stack,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material';
import ArrowBackOutlinedIcon from '@mui/icons-material/ArrowBackOutlined';
import AutoAwesomeOutlinedIcon from '@mui/icons-material/AutoAwesomeOutlined';
import WorkOutlineIcon from '@mui/icons-material/WorkOutline';
import SchoolOutlinedIcon from '@mui/icons-material/SchoolOutlined';
import SendOutlinedIcon from '@mui/icons-material/SendOutlined';
import SearchOutlinedIcon from '@mui/icons-material/SearchOutlined';
import DescriptionOutlinedIcon from '@mui/icons-material/DescriptionOutlined';
import RefreshOutlinedIcon from '@mui/icons-material/RefreshOutlined';
import BookmarkAddedOutlinedIcon from '@mui/icons-material/BookmarkAddedOutlined';
import ArrowForwardOutlinedIcon from '@mui/icons-material/ArrowForwardOutlined';

import { useAuth } from '../context/AuthContext';
import { candidateService, recruitmentAiService } from '../services/api';
import FormattedMarkdownText from './FormattedMarkdownText';

const QA_STARTERS = [
  'Does their experience match key JD duties?',
  'Is their education directly aligned?',
  'Suggest 3 interview questions.',
];

/* ---------------------------------------------------------------------------
 * 2D interaction keyframes (steady-state "AI flagging" motion)
 * ------------------------------------------------------------------------- */
const spotlightSweep = keyframes`
  0% { background-position: 100% 0; box-shadow: 0 0 0 0 rgba(63, 122, 30, 0); }
  55% { background-position: 0% 0; }
  70% { box-shadow: 0 0 0 5px rgba(63, 122, 30, 0.18); }
  100% { background-position: 0% 0; box-shadow: 0 0 0 0 rgba(63, 122, 30, 0); }
`;

const termFlash = keyframes`
  0% { background-color: #FDECB8; box-shadow: 0 0 0 3px rgba(253, 185, 19, 0.35); }
  100% { background-color: rgba(255, 81, 0, 0.14); box-shadow: 0 0 0 0 rgba(253, 185, 19, 0); }
`;

const competencyPulse = keyframes`
  0% { box-shadow: 0 0 0 0 rgba(63, 122, 30, 0.55); }
  70% { box-shadow: 0 0 0 6px rgba(63, 122, 30, 0); }
  100% { box-shadow: 0 0 0 0 rgba(63, 122, 30, 0); }
`;

const missingBlink = keyframes`
  0%, 100% { opacity: 1; }
  25%, 75% { opacity: 0.3; }
  50% { opacity: 1; }
`;

const sectionScan = keyframes`
  0% { background-color: rgba(238, 247, 227, 0.95); box-shadow: inset 0 0 0 2px rgba(63, 122, 30, 0.25); }
  100% { background-color: #FFFFFF; box-shadow: none; }
`;

const barGrow = keyframes`
  0% { transform: scaleY(0); }
  100% { transform: scaleY(1); }
`;

const ringBurst = keyframes`
  0% { transform: scale(0.85); opacity: 0.75; }
  100% { transform: scale(1.65); opacity: 0; }
`;

const checkDraw = keyframes`
  0% { stroke-dashoffset: 30; }
  100% { stroke-dashoffset: 0; }
`;

const typingBounce = keyframes`
  0%, 80%, 100% { transform: translateY(0); opacity: 0.45; }
  40% { transform: translateY(-4px); opacity: 1; }
`;

function AnimatedCheck({ color = '#FFFFFF' }) {
  return (
    <Box
      component="svg"
      viewBox="0 0 24 24"
      aria-hidden="true"
      sx={{ width: 14, height: 14, display: 'block' }}
    >
      <Box
        component="path"
        d="M4 12.5l5 5L20 6.5"
        fill="none"
        stroke={color}
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        sx={{
          strokeDasharray: 30,
          strokeDashoffset: 30,
          animation: `${checkDraw} 0.45s 0.1s ease-out forwards`,
        }}
      />
    </Box>
  );
}

function TypingDots() {
  return (
    <Box component="span" sx={{ display: 'inline-flex', alignItems: 'center', gap: '3px' }}>
      {[0, 1, 2].map((i) => (
        <Box
          key={i}
          component="span"
          sx={{
            width: 5,
            height: 5,
            borderRadius: '50%',
            backgroundColor: '#5F6E78',
            animation: `${typingBounce} 1s ease-in-out infinite`,
            animationDelay: `${i * 0.15}s`,
          }}
        />
      ))}
    </Box>
  );
}

function escapeRegExp(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function HighlightedText({
  text,
  terms = [],
  activeQuote = '',
  spotlightNonce = 0,
  flashNonce = 0,
}) {
  const cleanTerms = useMemo(() => {
    const all = [...(activeQuote ? [activeQuote] : []), ...(terms || [])]
      .map((t) => String(t || '').trim())
      .filter((t) => t.length >= 3);
    return [...new Set(all)].sort((a, b) => b.length - a.length).slice(0, 12);
  }, [terms, activeQuote]);

  if (!cleanTerms.length || !text) {
    return <>{text}</>;
  }

  const regex = new RegExp(`(${cleanTerms.map(escapeRegExp).join('|')})`, 'gi');
  const parts = String(text).split(regex);
  const quoteLower = (activeQuote || '').trim().toLowerCase();

  return (
    <>
      {parts.map((part, idx) => {
        const lower = part.toLowerCase();
        const isQuoteMatch = quoteLower && lower === quoteLower;
        const isTermMatch =
          !isQuoteMatch && cleanTerms.some((t) => t.toLowerCase() === lower);
        if (isQuoteMatch) {
          // AI citation spotlight: a 2D highlighter sweep left -> right, then holds green.
          return (
            <Box
              component="mark"
              key={`quote-${idx}-${spotlightNonce}`}
              data-cv-spotlight="true"
              sx={{
                color: '#455560',
                px: 0.5,
                borderRadius: 0.75,
                fontWeight: 700,
                backgroundImage:
                  'linear-gradient(90deg, #D9EFBD 0%, #A9D96B 50%, transparent 50%, transparent 100%)',
                backgroundSize: '200% 100%',
                backgroundPosition: '100% 0',
                backgroundRepeat: 'no-repeat',
                animation: `${spotlightSweep} 1.3s ease-out forwards`,
              }}
            >
              {part}
            </Box>
          );
        }
        if (isTermMatch) {
          return (
            <Box
              component="mark"
              key={`term-${idx}-${flashNonce}`}
              data-cv-term="true"
              sx={{
                backgroundColor: 'rgba(255, 81, 0, 0.14)',
                color: '#455560',
                px: 0.35,
                borderRadius: 0.5,
                fontWeight: 500,
                animation: flashNonce ? `${termFlash} 0.9s ease-out` : 'none',
              }}
            >
              {part}
            </Box>
          );
        }
        return <Fragment key={idx}>{part}</Fragment>;
      })}
    </>
  );
}

export default function CandidateInteractiveFitPane({
  candidateRow,
  workspaceId,
  resultSetId,
  onBack,
  onShortlisted,
}) {
  const navigate = useNavigate();
  const { can } = useAuth();
  const canAsk = can('cv:upload');

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  // Interactive CV navigation & highlighting
  const [selectedSectionId, setSelectedSectionId] = useState('all');
  const [cvSearch, setCvSearch] = useState('');
  const [activeQuote, setActiveQuote] = useState('');
  const sectionRefs = useRef({});
  const cvScrollRef = useRef(null);

  // 2D interaction effect triggers
  const [spotlightNonce, setSpotlightNonce] = useState(0);
  const [termFlashNonce, setTermFlashNonce] = useState(0);
  const [fitRevealNonce, setFitRevealNonce] = useState(0);
  const [shortlistBurst, setShortlistBurst] = useState(0);

  // Candidate-scoped Q&A
  const [qaMessages, setQaMessages] = useState([]);
  const [qaInput, setQaInput] = useState('');
  const [asking, setAsking] = useState(false);
  const qaEndRef = useRef(null);

  const candidateId = candidateRow?.candidate;

  const loadFitData = useCallback(
    async (force = false) => {
      if (!candidateId || !workspaceId) return;
      if (force) setRefreshing(true);
      else setLoading(true);
      setError('');
      try {
        const res = await recruitmentAiService.getCandidateJDFit(
          candidateId,
          workspaceId,
          resultSetId,
          force
        );
        setData(res);
        setFitRevealNonce((n) => n + 1);
      } catch (err) {
        setError(
          err?.response?.data?.detail || 'Unable to load interactive CV and JD fit analysis.'
        );
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [candidateId, workspaceId, resultSetId]
  );

  useEffect(() => {
    if (candidateId) {
      setSelectedSectionId('all');
      setCvSearch('');
      setActiveQuote('');
      setQaMessages([]);
      setQaInput('');
      setSpotlightNonce(0);
      setTermFlashNonce(0);
      setShortlistBurst(0);
      loadFitData(false);
    }
  }, [candidateId, loadFitData]);

  useEffect(() => {
    qaEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [qaMessages.length, asking]);

  // Scroll the first matched term into view after a competency chip click.
  useEffect(() => {
    if (!termFlashNonce) return undefined;
    const timer = setTimeout(() => {
      const mark = cvScrollRef.current?.querySelector('[data-cv-term="true"]');
      if (mark) mark.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 120);
    return () => clearTimeout(timer);
  }, [termFlashNonce]);

  const handleJumpToCitation = (sectionHint, quote) => {
    setSelectedSectionId('all');
    setActiveQuote(quote || '');
    setSpotlightNonce((n) => n + 1);
    const sections = data?.cv_sections || [];
    const hintLower = (sectionHint || '').toLowerCase();
    const target =
      sections.find(
        (s) =>
          s.title.toLowerCase().includes(hintLower) ||
          (quote && s.content.toLowerCase().includes(quote.toLowerCase()))
      ) || sections[0];

    setTimeout(() => {
      const mark = cvScrollRef.current?.querySelector('[data-cv-spotlight="true"]');
      if (mark) {
        mark.scrollIntoView({ behavior: 'smooth', block: 'center' });
      } else if (target && sectionRefs.current[target.id]) {
        sectionRefs.current[target.id]?.scrollIntoView({
          behavior: 'smooth',
          block: 'start',
        });
      }
    }, 80);
  };

  const handleCompetencyClick = (term) => {
    setSelectedSectionId('all');
    setActiveQuote('');
    setCvSearch(term);
    setTermFlashNonce((n) => n + 1);
  };

  const handleAskQuestion = async (override = null) => {
    const q = (override !== null ? override : qaInput).trim();
    if (!q || asking || !candidateId) return;
    const nextUserMsg = { role: 'user', content: q };
    const updatedHistory = [...qaMessages, nextUserMsg];
    setQaMessages(updatedHistory);
    if (override === null) setQaInput('');
    setAsking(true);
    try {
      const resp = await recruitmentAiService.askCandidateQuestion(
        candidateId,
        workspaceId,
        q,
        qaMessages
      );
      setQaMessages([
        ...updatedHistory,
        { role: 'assistant', content: resp.answer },
      ]);
    } catch (err) {
      setQaMessages([
        ...updatedHistory,
        {
          role: 'assistant',
          content:
            err?.response?.data?.detail || 'Could not retrieve answer for this candidate.',
        },
      ]);
    } finally {
      setAsking(false);
    }
  };

  const handleShortlist = async () => {
    if (!candidateId) return;
    await candidateService.updateCandidate(candidateId, { status: 'shortlisted' });
    setShortlistBurst((n) => n + 1);
    await loadFitData(false);
    onShortlisted?.();
  };

  const sections = data?.cv_sections || [];
  const filteredSections = sections.filter((sec) => {
    if (selectedSectionId !== 'all' && sec.id !== selectedSectionId) return false;
    if (cvSearch.trim()) {
      const q = cvSearch.trim().toLowerCase();
      return (
        sec.title.toLowerCase().includes(q) || sec.content.toLowerCase().includes(q)
      );
    }
    return true;
  });

  const fit = data?.fit_analysis || {};
  const expFit = fit.experience_fit || {};
  const eduFit = fit.education_fit || {};
  const highlightTerms = [
    ...(fit.highlighted_terms || []),
    ...(cvSearch.trim() ? [cvSearch.trim()] : []),
  ];

  // AI-flagged core competencies: deduped highlighted terms, classified by CV presence.
  const competencyTerms = [];
  const seenCompetencyTerms = new Set();
  (fit.highlighted_terms || []).forEach((rawTerm) => {
    const term = String(rawTerm || '').trim();
    const key = term.toLowerCase();
    if (term.length < 2 || seenCompetencyTerms.has(key)) return;
    seenCompetencyTerms.add(key);
    competencyTerms.push(term);
  });
  const cvTextLower = sections
    .map((sec) => `${sec.title}\n${sec.content}`)
    .join('\n')
    .toLowerCase();
  const competencies = competencyTerms.slice(0, 12).map((term) => ({
    term,
    matched: cvTextLower.includes(term.toLowerCase()),
  }));
  const aiTermList = competencyTerms.map((term) => term.toLowerCase());
  const sectionIsFlagged = (sec) => {
    const body = `${sec.title}\n${sec.content}`.toLowerCase();
    return aiTermList.some((term) => body.includes(term));
  };

  const rankNum = data?.ranking?.rank ?? candidateRow?.rank;
  const scoreVal = data?.ranking?.overall_score ?? candidateRow?.overall_score;
  const candInfo = data?.candidate || {};
  const sourceDoc = data?.source_document;

  return (
    <Box
      sx={{
        flex: 1,
        minWidth: 0,
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        overflow: 'hidden',
        backgroundColor: '#FFFFFF',
      }}
    >
      {/* IN-BOT CANDIDATE SUB-HEADER */}
      <Box
        sx={{
          px: { xs: 2, sm: 3 },
          py: 1.5,
          backgroundColor: '#FFFFFF',
          borderBottom: '1px solid #E8E8E8',
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 1.5,
          flexShrink: 0,
        }}
      >
        <Stack direction="row" spacing={1.5} alignItems="center" flexWrap="wrap" sx={{ minWidth: 0 }}>
          <Button
            size="small"
            variant="outlined"
            startIcon={<ArrowBackOutlinedIcon fontSize="small" />}
            onClick={onBack}
          >
            Back to Chat
          </Button>
          {rankNum != null && (
            <Chip
              size="small"
              label={`Rank #${rankNum}${scoreVal != null ? ` • ${scoreVal}/100` : ''}`}
              color={Number(scoreVal) >= 75 ? 'success' : 'primary'}
              sx={{ fontWeight: 700 }}
            />
          )}
          <Box sx={{ minWidth: 0 }}>
            <Typography variant="subtitle1" sx={{ fontWeight: 700, lineHeight: 1.2 }} noWrap>
              {candInfo.full_name || candidateRow?.candidate_name || 'Candidate CV'}
            </Typography>
            <Typography variant="caption" color="text.secondary" noWrap display="block">
              {[candInfo.email, candInfo.phone, sourceDoc?.original_filename]
                .filter(Boolean)
                .join(' • ')}
            </Typography>
          </Box>
          {candInfo.status === 'shortlisted' && (
            <Box sx={{ position: 'relative', display: 'inline-flex' }}>
              <Chip
                key={`shortlisted-${shortlistBurst}`}
                size="small"
                label="Shortlisted"
                color="success"
                icon={<AnimatedCheck />}
                sx={{ fontWeight: 700 }}
              />
              {shortlistBurst > 0 && (
                <Box
                  component="span"
                  sx={{
                    position: 'absolute',
                    inset: -3,
                    borderRadius: '999px',
                    border: '2px solid #3F7A1E',
                    pointerEvents: 'none',
                    animation: `${ringBurst} 0.8s ease-out both`,
                  }}
                />
              )}
            </Box>
          )}
        </Stack>

        <Stack direction="row" spacing={1} alignItems="center">
          {sourceDoc?.id && (
            <Button
              size="small"
              variant="outlined"
              startIcon={<DescriptionOutlinedIcon fontSize="small" />}
              onClick={() => navigate(`/documents/${sourceDoc.id}`)}
            >
              Original File
            </Button>
          )}
          <Tooltip title="Regenerate Experience & Education JD Fit">
            <span>
              <Button
                size="small"
                variant="outlined"
                disabled={refreshing || loading}
                startIcon={
                  refreshing ? (
                    <CircularProgress size={14} />
                  ) : (
                    <RefreshOutlinedIcon fontSize="small" />
                  )
                }
                onClick={() => loadFitData(true)}
              >
                Refresh AI Fit
              </Button>
            </span>
          </Tooltip>
          {canAsk && candInfo.status !== 'shortlisted' && (
            <Button
              size="small"
              variant="contained"
              color="success"
              startIcon={<BookmarkAddedOutlinedIcon fontSize="small" />}
              onClick={handleShortlist}
            >
              Shortlist
            </Button>
          )}
        </Stack>
      </Box>

      {error && (
        <Alert severity="error" sx={{ borderRadius: 0, flexShrink: 0 }}>
          {error}
        </Alert>
      )}

      {loading ? (
        <Box
          sx={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 1.5,
          }}
        >
          <CircularProgress />
          <Typography variant="body2" color="text.secondary">
            Loading interactive CV and analyzing Experience & Education fit against the JD...
          </Typography>
        </Box>
      ) : (
        <Box
          sx={{
            flex: 1,
            minHeight: 0,
            display: 'flex',
            flexDirection: { xs: 'column', lg: 'row' },
            overflow: 'hidden',
          }}
        >
          {/* LEFT PANE: INTERACTIVE CV VIEWER */}
          <Box
            sx={{
              flex: { xs: 'none', lg: 1.1 },
              height: { xs: '46%', lg: '100%' },
              display: 'flex',
              flexDirection: 'column',
              borderRight: { lg: '1px solid #E8E8E8' },
              borderBottom: { xs: '1px solid #E8E8E8', lg: 'none' },
              backgroundColor: '#F8F8F8',
              overflow: 'hidden',
            }}
          >
            <Box
              sx={{
                px: 2.25,
                py: 1.25,
                backgroundColor: '#FFFFFF',
                borderBottom: '1px solid #E8E8E8',
                flexShrink: 0,
              }}
            >
              <Stack spacing={1}>
                <Stack direction="row" justifyContent="space-between" alignItems="center" spacing={1}>
                  <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                    Interactive CV Document
                  </Typography>
                  <TextField
                    size="small"
                    placeholder="Search in CV..."
                    value={cvSearch}
                    onChange={(e) => setCvSearch(e.target.value)}
                    sx={{ width: 190 }}
                    InputProps={{
                      startAdornment: (
                        <InputAdornment position="start">
                          <SearchOutlinedIcon fontSize="small" />
                        </InputAdornment>
                      ),
                    }}
                  />
                </Stack>

                <Stack direction="row" spacing={0.75} sx={{ overflowX: 'auto', pb: 0.25 }}>
                  <Chip
                    size="small"
                    label="All Sections"
                    clickable
                    color={selectedSectionId === 'all' ? 'primary' : 'default'}
                    variant={selectedSectionId === 'all' ? 'filled' : 'outlined'}
                    onClick={() => setSelectedSectionId('all')}
                  />
                  {sections.map((sec) => (
                    <Chip
                      key={sec.id}
                      size="small"
                      label={sec.title}
                      clickable
                      color={selectedSectionId === sec.id ? 'primary' : 'default'}
                      variant={selectedSectionId === sec.id ? 'filled' : 'outlined'}
                      onClick={() => setSelectedSectionId(sec.id)}
                      sx={{ flexShrink: 0 }}
                    />
                  ))}
                </Stack>

                {competencies.length > 0 && (
                  <Box>
                    <Typography
                      variant="caption"
                      sx={{ fontWeight: 700, color: 'text.secondary', display: 'block', mb: 0.6 }}
                    >
                      AI-flagged core competencies
                    </Typography>
                    <Stack
                      key={candidateId}
                      direction="row"
                      spacing={0.75}
                      useFlexGap
                      flexWrap="wrap"
                    >
                      {competencies.map((comp) => (
                        <Tooltip
                          key={comp.term}
                          title={
                            comp.matched
                              ? `Highlight “${comp.term}” in the CV`
                              : 'Not explicitly found in CV — verify with candidate'
                          }
                        >
                          <Box
                            onClick={() => comp.matched && handleCompetencyClick(comp.term)}
                            sx={{
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: 0.6,
                              px: 1,
                              py: 0.3,
                              borderRadius: 999,
                              border: '1px solid',
                              borderColor: comp.matched
                                ? 'rgba(63, 122, 30, 0.35)'
                                : 'rgba(138, 90, 0, 0.35)',
                              backgroundColor: comp.matched
                                ? 'rgba(238, 247, 227, 0.55)'
                                : 'rgba(255, 244, 214, 0.6)',
                              color: comp.matched ? '#2F5E16' : '#6F4A00',
                              cursor: comp.matched ? 'pointer' : 'default',
                              fontSize: '0.7rem',
                              fontWeight: 500,
                              whiteSpace: 'nowrap',
                              transition: 'transform 0.15s ease, box-shadow 0.15s ease',
                              '&:hover': comp.matched
                                ? {
                                    transform: 'translateY(-1px)',
                                    boxShadow: '0 2px 6px rgba(69, 85, 96, 0.10)',
                                  }
                                : undefined,
                            }}
                          >
                            <Box
                              component="span"
                              sx={{
                                width: 6,
                                height: 6,
                                borderRadius: '50%',
                                backgroundColor: comp.matched ? '#3F7A1E' : '#8A5A00',
                                animation: comp.matched
                                  ? `${competencyPulse} 2.2s ease-out infinite`
                                  : `${missingBlink} 0.55s ease-in-out 3`,
                              }}
                            />
                            {comp.term}
                          </Box>
                        </Tooltip>
                      ))}
                    </Stack>
                  </Box>
                )}
              </Stack>
            </Box>

            <Box ref={cvScrollRef} sx={{ flex: 1, overflowY: 'auto', p: 2.25 }}>
              {filteredSections.length === 0 ? (
                <Typography variant="body2" color="text.secondary">
                  {sections.length === 0
                    ? data?.markdown_content || 'No structured CV content found.'
                    : 'No CV sections match your filter.'}
                </Typography>
              ) : (
                <Stack spacing={1.75}>
                  {filteredSections.map((sec, secIdx) => {
                    const flagged = sectionIsFlagged(sec);
                    return (
                    <Paper
                      key={`${sec.id}-${fitRevealNonce}`}
                      ref={(el) => {
                        sectionRefs.current[sec.id] = el;
                      }}
                      variant="outlined"
                      sx={{
                        p: 2,
                        borderRadius: 2.5,
                        borderColor: '#E8E8E8',
                        backgroundColor: '#FFFFFF',
                        ...(flagged
                          ? {
                              borderLeft: '3px solid #3F7A1E',
                              animation: `${sectionScan} 1.1s ease-out both`,
                              animationDelay: `${Math.min(secIdx * 60, 300)}ms`,
                            }
                          : {}),
                      }}
                    >
                      <Typography
                        variant="subtitle2"
                        sx={{ fontWeight: 700, color: 'text.primary', mb: 0.75 }}
                      >
                        {sec.title}
                      </Typography>
                      <Typography
                        variant="body2"
                        sx={{ whiteSpace: 'pre-wrap', lineHeight: 1.65, color: 'text.primary' }}
                      >
                        <HighlightedText
                          text={sec.content}
                          terms={highlightTerms}
                          activeQuote={activeQuote}
                          spotlightNonce={spotlightNonce}
                          flashNonce={termFlashNonce}
                        />
                      </Typography>
                    </Paper>
                    );
                  })}
                </Stack>
              )}
            </Box>
          </Box>

          {/* RIGHT PANE: LLM JD-FIT BRIEFING + CANDIDATE Q&A */}
          <Box
            sx={{
              flex: { xs: 1, lg: 1 },
              display: 'flex',
              flexDirection: 'column',
              backgroundColor: '#FFFFFF',
              overflow: 'hidden',
              minHeight: 0,
            }}
          >
            <Box sx={{ flex: 1, overflowY: 'auto', p: 2.25 }}>
              <Stack spacing={2.25}>
                <Paper
                  elevation={0}
                  sx={{
                    p: 1.75,
                    borderRadius: 2.5,
                    backgroundColor: 'rgba(255, 81, 0, 0.06)',
                    border: '1px solid rgba(255, 81, 0, 0.25)',
                  }}
                >
                  <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 0.5 }}>
                    <AutoAwesomeOutlinedIcon fontSize="small" color="primary" />
                    <Typography variant="subtitle2" sx={{ fontWeight: 700, color: 'text.primary' }}>
                      JD Fit Summary — {data?.workspace?.job_title}
                    </Typography>
                  </Stack>
                  <Typography variant="body2" sx={{ fontWeight: 500, color: 'text.primary' }}>
                    {fit.fit_headline || 'Review how experience and education map to the Job Description.'}
                  </Typography>
                </Paper>

                {/* PROFESSIONAL EXPERIENCE FIT */}
                <Box>
                  <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 0.75 }}>
                    <WorkOutlineIcon fontSize="small" color="primary" />
                    <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
                      Professional Experience Fit
                    </Typography>
                  </Stack>
                  <Typography variant="body2" sx={{ mb: 1.25, lineHeight: 1.65 }}>
                    {expFit.summary || 'No experience summary available.'}
                  </Typography>

                  <Stack spacing={1}>
                    {(expFit.matching_roles || []).map((role, idx) => {
                      const revealDelay = Math.min(idx * 0.09, 0.45);
                      return (
                        <motion.div
                          key={`${idx}-${fitRevealNonce}`}
                          initial={{ opacity: 0, y: 10 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ duration: 0.3, delay: revealDelay, ease: 'easeOut' }}
                        >
                          <Paper
                            variant="outlined"
                            onClick={() => handleJumpToCitation(role.cv_section, role.cv_quote)}
                            sx={{
                              position: 'relative',
                              overflow: 'hidden',
                              p: 1.5,
                              borderRadius: 2,
                              cursor: 'pointer',
                              borderColor: '#E8E8E8',
                              '&:hover': {
                                borderColor: 'primary.main',
                                backgroundColor: '#F8F8F8',
                              },
                            }}
                          >
                            <Box
                              sx={{
                                position: 'absolute',
                                left: 0,
                                top: 0,
                                bottom: 0,
                                width: 3,
                                backgroundColor: 'primary.main',
                                transformOrigin: 'top',
                                animation: `${barGrow} 0.45s ease-out both`,
                                animationDelay: `${revealDelay + 0.1}s`,
                              }}
                            />
                            <Stack direction="row" justifyContent="space-between" alignItems="center">
                              <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                                {role.role_or_org}
                              </Typography>
                              {role.duration && (
                                <Chip size="small" label={role.duration} variant="outlined" />
                              )}
                            </Stack>
                            <Typography variant="caption" color="text.primary" display="block" sx={{ mt: 0.5 }}>
                              {role.jd_alignment}
                            </Typography>
                            {role.cv_quote && (
                              <Stack
                                direction="row"
                                spacing={0.5}
                                alignItems="center"
                                sx={{ mt: 0.75, color: 'primary.dark' }}
                              >
                                <ArrowForwardOutlinedIcon sx={{ fontSize: 13 }} />
                                <Typography variant="caption" sx={{ fontStyle: 'italic' }}>
                                  &ldquo;{role.cv_quote}&rdquo; (Highlight in CV)
                                </Typography>
                              </Stack>
                            )}
                          </Paper>
                        </motion.div>
                      );
                    })}
                  </Stack>

                  {(expFit.experience_gaps || []).length > 0 && (
                    <Box sx={{ mt: 1 }}>
                      {expFit.experience_gaps.map((g, idx) => (
                        <Typography key={idx} variant="caption" color="warning.main" display="block">
                          • Verify / Gap: {g}
                        </Typography>
                      ))}
                    </Box>
                  )}
                </Box>

                <Divider />

                {/* EDUCATIONAL BACKGROUND FIT */}
                <Box>
                  <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 0.75 }}>
                    <SchoolOutlinedIcon fontSize="small" color="secondary" />
                    <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
                      Educational Background Fit
                    </Typography>
                  </Stack>
                  <Typography variant="body2" sx={{ mb: 1.25, lineHeight: 1.65 }}>
                    {eduFit.summary || 'No educational fit summary available.'}
                  </Typography>

                  <Stack spacing={1}>
                    {(eduFit.matching_credentials || []).map((cred, idx) => {
                      const revealDelay = Math.min(idx * 0.09, 0.4) + 0.2;
                      return (
                        <motion.div
                          key={`${idx}-${fitRevealNonce}`}
                          initial={{ opacity: 0, y: 10 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ duration: 0.3, delay: revealDelay, ease: 'easeOut' }}
                        >
                          <Paper
                            variant="outlined"
                            onClick={() => handleJumpToCitation(cred.cv_section, cred.cv_quote)}
                            sx={{
                              position: 'relative',
                              overflow: 'hidden',
                              p: 1.5,
                              borderRadius: 2,
                              cursor: 'pointer',
                              borderColor: '#E8E8E8',
                              '&:hover': {
                                borderColor: 'secondary.main',
                                backgroundColor: '#F8F8F8',
                              },
                            }}
                          >
                            <Box
                              sx={{
                                position: 'absolute',
                                left: 0,
                                top: 0,
                                bottom: 0,
                                width: 3,
                                backgroundColor: 'secondary.main',
                                transformOrigin: 'top',
                                animation: `${barGrow} 0.45s ease-out both`,
                                animationDelay: `${revealDelay + 0.1}s`,
                              }}
                            />
                            <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                              {cred.credential}
                            </Typography>
                            {cred.institution && (
                              <Typography variant="caption" color="text.secondary" display="block">
                                {cred.institution}
                              </Typography>
                            )}
                            <Typography variant="caption" color="text.primary" display="block" sx={{ mt: 0.5 }}>
                              {cred.jd_alignment}
                            </Typography>
                            {cred.cv_quote && (
                              <Stack
                                direction="row"
                                spacing={0.5}
                                alignItems="center"
                                sx={{ mt: 0.75, color: 'secondary.main' }}
                              >
                                <ArrowForwardOutlinedIcon sx={{ fontSize: 13 }} />
                                <Typography variant="caption" sx={{ fontStyle: 'italic' }}>
                                  &ldquo;{cred.cv_quote}&rdquo; (Highlight in CV)
                                </Typography>
                              </Stack>
                            )}
                          </Paper>
                        </motion.div>
                      );
                    })}
                  </Stack>
                </Box>

                {(fit.interview_focus || []).length > 0 && (
                  <>
                    <Divider />
                    <Box>
                      <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 0.75 }}>
                        Recommended Verification Questions
                      </Typography>
                      <Stack spacing={0.5}>
                        {fit.interview_focus.map((q, idx) => (
                          <Typography key={idx} variant="caption" color="text.secondary">
                            {idx + 1}. {q}
                          </Typography>
                        ))}
                      </Stack>
                    </Box>
                  </>
                )}

                {qaMessages.length > 0 && (
                  <>
                    <Divider />
                    <Stack spacing={1}>
                      <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                        Ask About This Candidate
                      </Typography>
                      {qaMessages.map((m, idx) => (
                        <Paper
                          key={idx}
                          elevation={0}
                          sx={{
                            p: 1.5,
                            borderRadius: 2,
                            alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
                            maxWidth: '92%',
                            backgroundColor: m.role === 'user' ? 'primary.main' : '#F8F8F8',
                            color: m.role === 'user' ? '#FFFFFF' : 'text.primary',
                            border: m.role === 'user' ? 'none' : '1px solid #E8E8E8',
                          }}
                        >
                          {m.role === 'user' ? (
                            <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', color: 'inherit' }}>
                              {m.content}
                            </Typography>
                          ) : (
                            <FormattedMarkdownText content={m.content} />
                          )}
                        </Paper>
                      ))}
                      {asking && (
                        <Stack direction="row" spacing={1} alignItems="center">
                          <TypingDots />
                          <Typography variant="caption" color="text.secondary">
                            Checking candidate CV...
                          </Typography>
                        </Stack>
                      )}
                      <div ref={qaEndRef} />
                    </Stack>
                  </>
                )}
              </Stack>
            </Box>

            {canAsk && (
              <Box
                sx={{
                  p: 1.5,
                  borderTop: '1px solid #E8E8E8',
                  backgroundColor: '#F8F8F8',
                  flexShrink: 0,
                }}
              >
                <Stack direction="row" spacing={0.75} sx={{ overflowX: 'auto', mb: 1 }}>
                  {QA_STARTERS.map((q) => (
                    <Chip
                      key={q}
                      size="small"
                      label={q}
                      variant="outlined"
                      clickable
                      disabled={asking}
                      onClick={() => handleAskQuestion(q)}
                      sx={{ flexShrink: 0, backgroundColor: '#FFFFFF' }}
                    />
                  ))}
                </Stack>
                <Stack direction="row" spacing={1}>
                  <TextField
                    fullWidth
                    size="small"
                    placeholder={`Ask about ${candInfo.full_name || 'this candidate'}...`}
                    value={qaInput}
                    disabled={asking}
                    onChange={(e) => setQaInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        handleAskQuestion();
                      }
                    }}
                    sx={{ '& .MuiOutlinedInput-root': { backgroundColor: '#FFFFFF' } }}
                  />
                  <Button
                    variant="contained"
                    disabled={!qaInput.trim() || asking}
                    onClick={() => handleAskQuestion()}
                    endIcon={<SendOutlinedIcon />}
                  >
                    Ask
                  </Button>
                </Stack>
              </Box>
            )}
          </Box>
        </Box>
      )}
    </Box>
  );
}
