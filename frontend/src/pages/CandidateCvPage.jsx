import { useCallback, useMemo } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { Box } from '@mui/material';

import CandidateInteractiveFitPane from '../components/CandidateInteractiveFitPane';

/**
 * Dedicated CV + JD-Fit page opened from the AI Sorter Bot conversation.
 * Route: /workspaces/:id/bot/cv/:candidateId?result_set_id=...&conv=...
 */
export default function CandidateCvPage() {
  const { id: workspaceId, candidateId } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const resultSetId = searchParams.get('result_set_id');
  const convId = searchParams.get('conv');

  const candidateRow = useMemo(
    () => ({ candidate: candidateId }),
    [candidateId]
  );

  const handleBack = useCallback(() => {
    const query = convId ? `?conv=${encodeURIComponent(convId)}` : '';
    navigate(`/workspaces/${workspaceId}/bot${query}`);
  }, [navigate, workspaceId, convId]);

  return (
    <Box
      sx={{
        height: '100%',
        minHeight: 0,
        display: 'flex',
        flexDirection: 'column',
        overflow: 'hidden',
        backgroundColor: '#FFFFFF',
      }}
    >
      <CandidateInteractiveFitPane
        key={`${candidateId}-${resultSetId || 'active'}`}
        candidateRow={candidateRow}
        workspaceId={workspaceId}
        resultSetId={resultSetId}
        onBack={handleBack}
      />
    </Box>
  );
}
