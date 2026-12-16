import { useColorScheme } from 'react-native';

// Ziqio's look: slate and sky glass with a copper accent, the same colours as its first app.
// Panels are frosted glass (`blurTint`, `glass`, `rim`, `shine`) over a soft backdrop of glows.
// `up` marks a take-off, `flat` a stagnate; `good` and `bad` are used for real and missing data.
const light = {
  pageA: '#e6eefb',
  pageB: '#f7f1ea',
  orbs: [
    { x: 0.05, y: 0.04, r: 0.7, color: '#60a5fa', opacity: 0.55 },
    { x: 1.0, y: 0.32, r: 0.55, color: '#2dd4bf', opacity: 0.32 },
    { x: 0.15, y: 0.98, r: 0.7, color: '#fb923c', opacity: 0.3 },
  ],
  blurTint: 'systemUltraThinMaterialLight' as const,
  glass: 'rgba(255,255,255,0.36)',
  glassStrong: 'rgba(255,255,255,0.66)',
  glassFaint: 'rgba(255,255,255,0.22)',
  rim: 'rgba(255,255,255,0.8)',
  shine: 'rgba(255,255,255,0.95)',
  hairline: 'rgba(19,28,46,0.09)',
  lift: '0 14px 34px rgba(34,52,92,0.14)',
  ink: '#131c2e',
  ink2: 'rgba(19,28,46,0.66)',
  ink3: 'rgba(19,28,46,0.44)',
  up: '#c2571f',
  upGlass: 'rgba(240,132,68,0.22)',
  upRim: 'rgba(226,112,58,0.5)',
  flat: '#4a6282',
  flatGlass: 'rgba(98,124,160,0.16)',
  flatRim: 'rgba(98,124,160,0.38)',
  good: '#17805c',
  goodGlass: 'rgba(23,128,92,0.14)',
  bad: '#b23a4b',
  mine: 'rgba(64,124,222,0.28)',
  mineRim: 'rgba(120,170,245,0.6)',
  onAccent: '#ffffff',
};

const dark: typeof light = {
  pageA: '#0a1222',
  pageB: '#151019',
  orbs: [
    { x: 0.05, y: 0.04, r: 0.7, color: '#3b82f6', opacity: 0.5 },
    { x: 1.0, y: 0.32, r: 0.55, color: '#14b8a6', opacity: 0.28 },
    { x: 0.15, y: 0.98, r: 0.7, color: '#ea7832', opacity: 0.3 },
  ],
  blurTint: 'systemUltraThinMaterialDark' as unknown as typeof light.blurTint,
  glass: 'rgba(255,255,255,0.08)',
  glassStrong: 'rgba(255,255,255,0.17)',
  glassFaint: 'rgba(255,255,255,0.05)',
  rim: 'rgba(255,255,255,0.22)',
  shine: 'rgba(255,255,255,0.34)',
  hairline: 'rgba(255,255,255,0.1)',
  lift: '0 16px 36px rgba(0,0,0,0.42)',
  ink: '#f2f5fb',
  ink2: 'rgba(232,238,250,0.7)',
  ink3: 'rgba(232,238,250,0.46)',
  up: '#ffb07a',
  upGlass: 'rgba(240,132,68,0.24)',
  upRim: 'rgba(255,176,122,0.5)',
  flat: '#a9bcd6',
  flatGlass: 'rgba(140,165,200,0.16)',
  flatRim: 'rgba(169,188,214,0.36)',
  good: '#5fd7a8',
  goodGlass: 'rgba(95,215,168,0.14)',
  bad: '#ff8d9c',
  mine: 'rgba(74,134,232,0.34)',
  mineRim: 'rgba(140,185,255,0.5)',
  onAccent: '#1a1220',
};

export type Theme = typeof light;
export const palettes = { light, dark };

export function useTheme(): Theme {
  return useColorScheme() === 'dark' ? dark : light;
}

// Every digit the same width, so a number does not shift as it changes.
export const tabular = { fontVariant: ['tabular-nums' as const] };
