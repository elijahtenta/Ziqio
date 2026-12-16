import { DarkTheme, DefaultTheme, ThemeProvider } from 'expo-router';
import { Stack } from 'expo-router/stack';
import { StatusBar } from 'expo-status-bar';
import { useColorScheme } from 'react-native';

import { Opening } from '@/components/glass';
import { StoreProvider } from '@/store';
import { palettes } from '@/theme';

export default function RootLayout() {
  const dark = useColorScheme() === 'dark';
  const c = dark ? palettes.dark : palettes.light;
  const base = dark ? DarkTheme : DefaultTheme;
  const theme = { ...base, colors: { ...base.colors, background: c.pageA, card: c.pageA, text: c.ink, border: c.pageA, primary: c.up } };
  // No header bar: the screen draws its own, so the backdrop and the glass run to the top.
  return (
    <ThemeProvider value={theme}>
      <StatusBar style="auto" />
      <StoreProvider>
        <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: c.pageA } }} />
      </StoreProvider>
      <Opening name="Ziqio" logo={require('@/assets/images/icon.png')} />
    </ThemeProvider>
  );
}
