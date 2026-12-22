import { Box, Paper, Stack, Typography } from '@mui/material';

import BRAC_IED from '../theme/brand';

export default function StatCard({
  title,
  value,
  subtitle,
  icon,
  accentColor = BRAC_IED.colors.orange,
}) {
  return (
    <Paper sx={{ p: 2.5, height: '100%' }}>
      <Stack direction="row" justifyContent="space-between" alignItems="flex-start" spacing={2}>
        <Box>
          <Typography variant="subtitle2" sx={{ mb: 0.75 }}>
            {title}
          </Typography>
          <Typography variant="h4" sx={{ color: 'text.primary', mb: 0.5 }}>
            {value}
          </Typography>
          {subtitle && (
            <Typography variant="caption" color="text.secondary">
              {subtitle}
            </Typography>
          )}
        </Box>
        {icon && (
          <Box
            sx={{
              p: 1.1,
              borderRadius: 2,
              backgroundColor: `${accentColor}12`,
              color: accentColor,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            {icon}
          </Box>
        )}
      </Stack>
    </Paper>
  );
}
