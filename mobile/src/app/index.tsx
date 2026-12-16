import { Stack } from 'expo-router/stack';
import { KeyboardAvoidingView, Platform, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Backdrop, Glass, Segments } from '@/components/glass';
import { Chat } from '@/screens/chat';
import { DataScreen } from '@/screens/data';
import { SongScreen } from '@/screens/song';
import { type Tab, useStore } from '@/store';
import { useTheme } from '@/theme';

const TABS: { value: Tab; label: string }[] = [
  { value: 'chat', label: 'Chat' },
  { value: 'song', label: 'Song' },
  { value: 'data', label: 'Data' },
];

export default function Home() {
  const t = useTheme();
  const { tab, setTab, analysis, online } = useStore();
  const open = analysis?.track ? `${analysis.track.title} by ${analysis.track.artist}` : analysis?.dataset.name;
  const status = online == null ? 'Connecting…' : online ? 'Connected' : 'Offline';
  return (
    <View style={[styles.fill, { backgroundColor: t.pageA }]}>
      <Stack.Screen options={{ title: 'Ziqio' }} />
      <Backdrop />
      <SafeAreaView style={styles.fill} edges={['top', 'left', 'right', 'bottom']}>
        <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
          <View style={styles.inner}>
            <Glass pad={12}>
              <View style={styles.head}>
                <Text accessibilityRole="header" style={[styles.name, { color: t.ink }]}>Ziqio</Text>
                <Text numberOfLines={1} style={[styles.open, { color: t.ink2 }]}>{open ?? 'Song analyst'}</Text>
                <View style={styles.status} accessible accessibilityLabel={status}>
                  <View style={[styles.dot, { backgroundColor: online ? t.good : online === false ? t.bad : t.ink3 }]} />
                  <Text style={[styles.statusText, { color: t.ink2 }]}>{status}</Text>
                </View>
              </View>
              <Segments options={TABS} value={tab} onChange={setTab} />
            </Glass>
            {/* All three stay mounted, so a half-typed message or link survives a look at another tab. */}
            <View style={[styles.fill, tab === 'chat' ? null : styles.hidden]}><Chat /></View>
            <View style={[styles.fill, tab === 'song' ? null : styles.hidden]}><SongScreen /></View>
            <View style={[styles.fill, tab === 'data' ? null : styles.hidden]}><DataScreen /></View>
          </View>
        </KeyboardAvoidingView>
      </SafeAreaView>
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  hidden: { display: 'none' },
  inner: { flex: 1, width: '100%', maxWidth: 620, alignSelf: 'center', paddingHorizontal: 14, paddingTop: 6, paddingBottom: 8 },
  head: { flexDirection: 'row', alignItems: 'baseline', gap: 10, marginBottom: 10, paddingHorizontal: 4 },
  name: { fontSize: 26, fontWeight: '700' },
  open: { flex: 1, fontSize: 14 },
  status: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  dot: { width: 8, height: 8, borderRadius: 4 },
  statusText: { fontSize: 13 },
});
