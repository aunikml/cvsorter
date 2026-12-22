import { createTheme } from '@mui/material/styles';

import BRAC_IED from './brand';

const { colors, fonts, categories } = BRAC_IED;

const theme = createTheme({
  palette: {
    mode: 'light',
    primary: {
      main: colors.orange,
      light: colors.orangeLight,
      dark: colors.orangeDark,
      contrastText: colors.surface,
    },
    secondary: {
      main: colors.pantone432,
      light: colors.pantone432Light,
      dark: colors.pantone432Dark,
      contrastText: colors.surface,
    },
    background: {
      default: colors.pageBg,
      paper: colors.surface,
    },
    text: {
      primary: colors.pantone432,
      secondary: colors.textSecondary,
      disabled: colors.coolGray7,
    },
    divider: colors.border,
    success: {
      main: colors.success,
      light: colors.successLight,
      dark: colors.successDark,
      contrastText: colors.surface,
    },
    warning: {
      main: colors.warning,
      light: colors.warningLight,
      dark: colors.warningDark,
      contrastText: colors.surface,
    },
    error: {
      main: colors.error,
      light: colors.errorLight,
      dark: colors.errorDark,
      contrastText: colors.surface,
    },
    info: {
      main: colors.info,
      light: colors.infoLight,
      dark: colors.infoDark,
      contrastText: colors.surface,
    },
    // BRAC IED brand palette & program/pillar category tokens
    brand: {
      ...colors,
      categories,
    },
  },
  typography: {
    fontFamily: fonts.latin,
    fontWeightLight: 300,
    fontWeightRegular: 400,
    fontWeightMedium: 500,
    fontWeightBold: 700,
    h4: {
      fontWeight: 700,
      letterSpacing: '-0.02em',
      fontSize: '1.625rem',
    },
    h5: {
      fontWeight: 700,
      letterSpacing: '-0.015em',
      fontSize: '1.25rem',
    },
    h6: {
      fontWeight: 700,
      fontSize: '1rem',
    },
    subtitle1: {
      fontWeight: 500,
    },
    subtitle2: {
      fontWeight: 500,
      fontSize: '0.8125rem',
      color: colors.pantone432,
    },
    body1: {
      fontWeight: 400,
    },
    body2: {
      color: colors.pantone432,
      fontWeight: 400,
    },
    caption: {
      fontWeight: 400,
    },
    button: {
      fontWeight: 700,
      textTransform: 'none',
    },
    overline: {
      fontWeight: 500,
    },
  },
  shape: {
    borderRadius: 10,
  },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        body: {
          backgroundColor: colors.pageBg,
          color: colors.pantone432,
        },
        '::selection': {
          backgroundColor: 'rgba(255, 81, 0, 0.2)',
        },
      },
    },
    MuiPaper: {
      defaultProps: {
        elevation: 0,
      },
      styleOverrides: {
        root: {
          border: `1px solid ${colors.border}`,
          boxShadow: '0 1px 2px rgba(69, 85, 96, 0.06)',
        },
      },
    },
    MuiButton: {
      styleOverrides: {
        root: {
          textTransform: 'none',
          fontWeight: 700,
          borderRadius: 8,
        },
        containedPrimary: {
          '&:hover': {
            backgroundColor: colors.orangeDark,
          },
        },
        outlinedPrimary: {
          borderColor: colors.orange,
          color: colors.orangeDark,
          '&:hover': {
            borderColor: colors.orangeDark,
            backgroundColor: 'rgba(255, 81, 0, 0.06)',
          },
        },
        textPrimary: {
          color: colors.orangeDark,
        },
      },
    },
    MuiChip: {
      styleOverrides: {
        root: {
          fontWeight: 500,
        },
      },
    },
    MuiTabs: {
      styleOverrides: {
        indicator: {
          backgroundColor: colors.orange,
          height: 3,
        },
      },
    },
    MuiTab: {
      styleOverrides: {
        root: {
          textTransform: 'none',
          fontWeight: 500,
          '&.Mui-selected': {
            color: colors.orangeDark,
            fontWeight: 700,
          },
        },
      },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          backgroundColor: colors.surface,
          '& .MuiOutlinedInput-notchedOutline': {
            borderColor: colors.coolGray7,
          },
          '&:hover .MuiOutlinedInput-notchedOutline': {
            borderColor: colors.pantone432,
          },
          '&.Mui-focused .MuiOutlinedInput-notchedOutline': {
            borderColor: colors.orange,
            borderWidth: 2,
          },
        },
      },
    },
    MuiInputLabel: {
      styleOverrides: {
        root: {
          color: colors.textSecondary,
          '&.Mui-focused': {
            color: colors.orangeDark,
          },
        },
      },
    },
    MuiTooltip: {
      styleOverrides: {
        tooltip: {
          backgroundColor: colors.pantone432,
          fontSize: '0.75rem',
        },
      },
    },
    MuiLink: {
      styleOverrides: {
        root: {
          color: colors.orangeDark,
        },
      },
    },
    MuiTableCell: {
      styleOverrides: {
        head: {
          fontWeight: 500,
          fontSize: '0.75rem',
          textTransform: 'uppercase',
          letterSpacing: '0.04em',
          color: colors.pantone432,
          backgroundColor: colors.pageBg,
          borderBottom: `1px solid ${colors.border}`,
        },
        body: {
          borderBottom: `1px solid ${colors.border}`,
        },
      },
    },
  },
});

export default theme;
