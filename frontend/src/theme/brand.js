/**
 * BRAC IED brand tokens (single source of truth for the frontend theme).
 *
 * Exact brand palette:
 *   Primary:   Orange 021 #FF5100, Cool Gray 7 #ADAFB2, Pantone 432 #455560
 *   Secondary: Pink #CA489A, Green #8DC63F, Yellow #FDB913, Purple #6D68AF, Blue #44C8F5
 *
 * A few accessible supporting tones (orangeDark, textSecondary, semantic status colours)
 * are derived from the brand palette for readable text/contrast on light surfaces.
 */
export const BRAC_IED = {
  colors: {
    // Primary palette
    orange: '#FF5100',
    orangeLight: '#FF7A33',
    orangeDark: '#C43F00',
    coolGray7: '#ADAFB2',
    pantone432: '#455560',
    pantone432Light: '#6B7B87',
    pantone432Dark: '#2F3A42',

    // Secondary palette
    pink: '#CA489A',
    green: '#8DC63F',
    yellow: '#FDB913',
    purple: '#6D68AF',
    blue: '#44C8F5',

    // Neutral interface surfaces / text
    pageBg: '#F8F8F8',
    surface: '#FFFFFF',
    hoverBg: '#F3F3F3',
    border: '#E8E8E8',
    muted: '#777777',
    textSecondary: '#5F6E78', // accessible muted slate derived from Pantone 432

    // Accessible semantic tones derived from the brand palette
    success: '#3F7A1E',
    successDark: '#2F5E16',
    successLight: '#EEF7E3',
    successSoft: '#D9EFBD',
    successBright: '#A9D96B',
    warning: '#8A5A00',
    warningDark: '#6F4A00',
    warningLight: '#FFF4D6',
    warningSoft: '#FDE7B0',
    warningTint: '#FDECB8',
    error: '#B42318',
    errorDark: '#8F1D14',
    errorLight: '#FDECEA',
    info: '#1B7C9E',
    infoDark: '#145F7A',
    infoLight: '#E3F6FD',
  },

  // Program / pillar category coding (use only where such categories exist)
  categories: {
    earlyChildhoodAndPlay: '#FDB913', // Yellow
    teachingAndLearning: '#6D68AF', // Purple
    mentalHealth: '#8DC63F', // Green
    careAndCompassion: '#CA489A', // Pink
    climateChange: '#44C8F5', // Blue
  },

  fonts: {
    // Quicksand is the Latin primary; Bengali-capable brand fonts follow as per-glyph fallbacks.
    // Kohinoor Bangla (Unicode) / Sutonny MJ (Bijoy) are not bundled — Noto Sans Bengali is
    // loaded as the web-safe Bengali fallback.
    latin:
      "'Quicksand', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Kohinoor Bangla', 'Sutonny MJ', 'Noto Sans Bengali', sans-serif",
    bengali:
      "'Kohinoor Bangla', 'Sutonny MJ', 'Noto Sans Bengali', 'Noto Sans Bengali UI', sans-serif",
    mono: "'JetBrains Mono', Consolas, 'Courier New', monospace",
  },
};

export default BRAC_IED;
