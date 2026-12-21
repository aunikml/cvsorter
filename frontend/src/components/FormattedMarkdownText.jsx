import { Fragment } from 'react';
import { Box, Stack, Typography } from '@mui/material';

/**
 * Safely parse inline Markdown tokens (***bold italic***, **bold**, *italic*, `code`)
 * without using dangerouslySetInnerHTML.
 */
function renderInlineTokens(text) {
  const source = String(text || '');
  const tokenRegex = /(\*\*\*[^*]+\*\*\*|\*\*[^*]+\*\*|__[^_]+__|\*[^*\n]+\*|_[^_\n]+_|`[^`\n]+`)/g;
  const parts = source.split(tokenRegex);

  return parts.map((part, idx) => {
    if (!part) return null;

    if (part.startsWith('***') && part.endsWith('***') && part.length > 6) {
      return (
        <Box component="strong" key={idx} sx={{ fontWeight: 700, fontStyle: 'italic' }}>
          {part.slice(3, -3)}
        </Box>
      );
    }
    if (
      ((part.startsWith('**') && part.endsWith('**')) ||
        (part.startsWith('__') && part.endsWith('__'))) &&
      part.length > 4
    ) {
      return (
        <Box component="strong" key={idx} sx={{ fontWeight: 700 }}>
          {part.slice(2, -2)}
        </Box>
      );
    }
    if (
      ((part.startsWith('*') && part.endsWith('*')) ||
        (part.startsWith('_') && part.endsWith('_'))) &&
      part.length > 2
    ) {
      return (
        <Box component="em" key={idx} sx={{ fontStyle: 'italic' }}>
          {part.slice(1, -1)}
        </Box>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <Box
          component="code"
          key={idx}
          sx={{
            px: 0.6,
            py: 0.15,
            borderRadius: 1,
            fontSize: '0.82em',
            fontFamily: 'monospace',
            backgroundColor: '#F1F5F9',
            border: '1px solid #E2E8F0',
          }}
        >
          {part.slice(1, -1)}
        </Box>
      );
    }
    return <Fragment key={idx}>{part}</Fragment>;
  });
}

/**
 * Lightweight, XSS-safe Markdown renderer for Gemini assistant responses
 * (headings, bullet lists including "*   ", numbered lists, bold, italic, inline code).
 */
export default function FormattedMarkdownText({ content, sx }) {
  const lines = String(content || '').replace(/\r\n/g, '\n').split('\n');

  return (
    <Stack spacing={0.75} sx={sx}>
      {lines.map((rawLine, idx) => {
        const trimmed = rawLine.trim();
        if (!trimmed) {
          return <Box key={idx} sx={{ height: 4 }} />;
        }

        // Headings (#, ##, ###, ####)
        const headingMatch = trimmed.match(/^(#{1,4})\s+(.*)$/);
        if (headingMatch) {
          const level = headingMatch[1].length;
          return (
            <Typography
              key={idx}
              variant={level <= 2 ? 'subtitle1' : 'subtitle2'}
              sx={{
                fontWeight: 700,
                color: 'text.primary',
                pt: idx === 0 ? 0 : 0.75,
                lineHeight: 1.4,
              }}
            >
              {renderInlineTokens(headingMatch[2])}
            </Typography>
          );
        }

        // Horizontal rule
        if (/^([-*_])\1{2,}$/.test(trimmed)) {
          return (
            <Box
              key={idx}
              sx={{ borderBottom: '1px solid #E2E8F0', my: 0.5 }}
            />
          );
        }

        // Bullet list item (*, -, •) with flexible whitespace (e.g. "*   **Title:**")
        const bulletMatch = rawLine.match(/^(\s*)[*\-•]\s+(.*)$/);
        if (bulletMatch) {
          const indentSpaces = bulletMatch[1].length;
          const level = Math.min(2, Math.floor(indentSpaces / 2));
          return (
            <Stack
              key={idx}
              direction="row"
              spacing={1}
              alignItems="flex-start"
              sx={{ pl: 0.5 + level * 2 }}
            >
              <Typography
                variant="body2"
                color="primary.main"
                sx={{ fontWeight: 700, lineHeight: 1.65, flexShrink: 0 }}
              >
                {level === 0 ? '•' : '◦'}
              </Typography>
              <Typography
                variant="body2"
                color="text.primary"
                sx={{ lineHeight: 1.65, flex: 1, minWidth: 0 }}
              >
                {renderInlineTokens(bulletMatch[2])}
              </Typography>
            </Stack>
          );
        }

        // Numbered list item (e.g. "1.  **Title:**")
        const orderedMatch = rawLine.match(/^(\s*)(\d+)\.\s+(.*)$/);
        if (orderedMatch) {
          const indentSpaces = orderedMatch[1].length;
          const level = Math.min(2, Math.floor(indentSpaces / 2));
          return (
            <Stack
              key={idx}
              direction="row"
              spacing={1}
              alignItems="flex-start"
              sx={{ pl: 0.5 + level * 2 }}
            >
              <Typography
                variant="body2"
                color="primary.main"
                sx={{ fontWeight: 700, lineHeight: 1.65, flexShrink: 0 }}
              >
                {orderedMatch[2]}.
              </Typography>
              <Typography
                variant="body2"
                color="text.primary"
                sx={{ lineHeight: 1.65, flex: 1, minWidth: 0 }}
              >
                {renderInlineTokens(orderedMatch[3])}
              </Typography>
            </Stack>
          );
        }

        // Standard paragraph
        return (
          <Typography
            key={idx}
            variant="body2"
            color="text.primary"
            sx={{ lineHeight: 1.65 }}
          >
            {renderInlineTokens(trimmed)}
          </Typography>
        );
      })}
    </Stack>
  );
}
