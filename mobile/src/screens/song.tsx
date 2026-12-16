import { useState } from 'react';
import { Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Svg, { Polyline } from 'react-native-svg';

import { type Analysis, type Call, count, dollars, type Idea, percent, type PlatformRow, type Song, type Track } from '@/api';
import { Badge, Button, Field, Glass, Label } from '@/components/glass';
import { useStore } from '@/store';
import { tabular, type Theme, useTheme } from '@/theme';

/** The song screen: a link box, then everything Ziqio read for the song or the data that is loaded. */
export function SongScreen() {
  const t = useTheme();
  const { analysis, busy, problem, loadLink } = useStore();
  const [link, setLink] = useState('');
  const read = () => {
    if (!link.trim()) return;
    loadLink(link);
    setLink('');
  };
  return (
    <ScrollView style={styles.fill} contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
      <Glass pad={8} radius={28}>
        <View style={styles.row}>
          <Field testID="link-input" value={link} onChangeText={setLink} placeholder="Paste a song link" keyboardType="url"
            onSubmitEditing={read} returnKeyType="go" style={styles.grow} />
          <Button testID="link-read" label="Read" kind="main" small onPress={read} disabled={!link.trim()} busy={!!busy} />
        </View>
      </Glass>
      <Text style={[styles.hint, { color: t.ink2 }]}>YouTube, YouTube Music, Spotify, Apple Music, SoundCloud or Deezer. One song&apos;s link.</Text>
      {busy ? <Text style={[styles.hint, { color: t.ink2 }]}>{busy}</Text> : null}
      {problem ? (
        <Glass tint={t.upGlass}><Text style={[styles.body, { color: t.ink }]}>{problem}</Text></Glass>
      ) : null}
      {analysis?.track ? <TrackView analysis={analysis} track={analysis.track} /> : null}
      {analysis && !analysis.track ? <DataView analysis={analysis} /> : null}
      {!analysis && !busy ? (
        <Glass><Text style={[styles.body, { color: t.ink2 }]}>Nothing is loaded yet. Paste a song link above and Ziqio reads its real numbers. Samples are on the Data tab and are always marked as samples.</Text></Glass>
      ) : null}
    </ScrollView>
  );
}

function CallCard({ call, t, modelNote }: { call: Call; t: Theme; modelNote: string }) {
  const up = call.label === 'take_off';
  return (
    <Glass tint={up ? t.upGlass : t.flatGlass}>
      <Label>Take off or stagnate</Label>
      <View style={styles.row}>
        <Badge text={up ? 'TAKE OFF' : 'STAGNATE'} color={up ? t.up : t.flat} fill={up ? t.upGlass : t.flatGlass} rim={up ? t.upRim : t.flatRim} />
        <Text style={[styles.strong, tabular, { color: t.ink }]}>{percent(call.probability)} chance of taking off</Text>
      </View>
      <Text style={[styles.body, { color: t.ink }]}>{call.headline}</Text>
      {call.reasons.map((r) => <Text key={r} style={[styles.small, { color: t.ink2 }]}>For: {r}</Text>)}
      {call.against.map((r) => <Text key={r} style={[styles.small, { color: t.ink2 }]}>Against: {r}</Text>)}
      <Text style={[styles.small, { color: t.ink3 }]}>{modelNote}</Text>
    </Glass>
  );
}

function PlatformLine({ row, t }: { row: PlatformRow; t: Theme }) {
  const estimate = row.money?.kind === 'estimate';
  return (
    <View style={[styles.platform, { borderTopColor: t.hairline }]}>
      <View style={styles.rowBetween}>
        <Text style={[styles.platformName, { color: t.ink }]}>{row.name}</Text>
        {row.match_words ? <Badge text={row.match_words.toUpperCase()} color={t.flat} fill={t.flatGlass} rim={t.flatRim} /> : null}
      </View>
      {row.streams != null ? (
        <Text style={[styles.figure, tabular, { color: t.ink }]}>{count(row.streams)} <Text style={[styles.body, { color: t.ink2 }]}>{row.streams_label}</Text></Text>
      ) : null}
      {row.status ? <Text style={[styles.body, { color: t.ink }]}>{row.status}</Text> : null}
      {row.item_title ? (
        <Pressable accessibilityRole="link" disabled={!row.url} onPress={() => row.url && Linking.openURL(row.url)}>
          <Text style={[styles.small, { color: t.ink2, textDecorationLine: row.url ? 'underline' : 'none' }]}>“{row.item_title}”{row.item_by ? ' by ' + row.item_by : ''}</Text>
        </Pressable>
      ) : null}
      {row.extra.length ? <Text style={[styles.small, tabular, { color: t.ink2 }]}>{row.extra.map((e) => `${count(e.value)} ${e.name}`).join(' · ')}</Text> : null}
      {row.average_per_day != null ? <Text style={[styles.small, tabular, { color: t.ink2 }]}>About {count(row.average_per_day)} a day on average since release (an average, not a daily count).</Text> : null}
      {row.source_words ? <Text style={[styles.small, { color: t.good }]}>{row.source_words}</Text> : null}
      <View style={styles.rowWrap}>
        {row.money ? <Badge text={estimate ? 'ESTIMATE' : 'ACTUAL'} color={estimate ? t.up : t.good} fill={estimate ? t.upGlass : t.goodGlass} /> : null}
        <Text style={[styles.body, styles.grow, { color: t.ink }]}>{row.money_words}</Text>
      </View>
    </View>
  );
}

function Ideas({ title, ideas, t }: { title: string; ideas: Idea[]; t: Theme }) {
  if (!ideas.length) return null;
  return (
    <Glass>
      <Label>{title}</Label>
      {ideas.map((idea) => (
        <View key={idea.title} style={styles.idea}>
          <Text style={[styles.strong, { color: t.ink }]}>{idea.title}</Text>
          <Text style={[styles.body, { color: t.ink }]}>{idea.text}</Text>
          <Text style={[styles.small, { color: t.ink2 }]}>Because: {idea.because}</Text>
        </View>
      ))}
    </Glass>
  );
}

function Rates({ track, t }: { track: Track; t: Theme }) {
  const { setRates, busy } = useStore();
  const [draft, setDraft] = useState<Record<string, { low: string; high: string }>>({});
  const value = (platform: string, side: 'low' | 'high', saved: number) => draft[platform]?.[side] ?? String(saved);
  const change = (platform: string, side: 'low' | 'high', text: string) => {
    const rate = track.rates.find((r) => r.platform === platform);
    if (!rate) return;
    setDraft((now) => ({ ...now, [platform]: { low: value(platform, 'low', rate.low), high: value(platform, 'high', rate.high), [side]: text } }));
  };
  const save = () => {
    const out: Record<string, [number, number]> = {};
    for (const rate of track.rates) out[rate.platform] = [Number(value(rate.platform, 'low', rate.low)), Number(value(rate.platform, 'high', rate.high))];
    setRates(out).then(() => setDraft({}));
  };
  return (
    <Glass>
      <Label>Per-stream rates behind the estimates</Label>
      <Text style={[styles.small, { color: t.ink2 }]}>Typical reported ranges in dollars per stream, not official rates. Change them to match your own statements.</Text>
      {track.rates.map((rate) => (
        <View key={rate.platform} style={styles.rateRow}>
          <Text style={[styles.body, styles.grow, { color: t.ink }]}>{rate.name}</Text>
          <Field value={value(rate.platform, 'low', rate.low)} onChangeText={(v) => change(rate.platform, 'low', v)} keyboardType="decimal-pad" style={styles.rate} accessibilityLabel={rate.name + ' low rate'} />
          <Text style={{ color: t.ink2 }}>to</Text>
          <Field value={value(rate.platform, 'high', rate.high)} onChangeText={(v) => change(rate.platform, 'high', v)} keyboardType="decimal-pad" style={styles.rate} accessibilityLabel={rate.name + ' high rate'} />
        </View>
      ))}
      <Button label="Use these rates" small onPress={save} disabled={!Object.keys(draft).length} busy={!!busy} style={styles.start} />
    </Glass>
  );
}

function Correction({ t }: { t: Theme }) {
  const { fixPlatform, busy } = useStore();
  const [link, setLink] = useState('');
  return (
    <Glass>
      <Label>Wrong or missing match?</Label>
      <Text style={[styles.small, { color: t.ink2 }]}>Paste the song&apos;s own page on that platform (for example its YouTube video or Apple Music page) and that row is replaced.</Text>
      <View style={[styles.row, styles.topGap]}>
        <Field value={link} onChangeText={setLink} placeholder="Paste that platform's link" keyboardType="url" style={styles.grow} />
        <Button label="Use it" small onPress={() => { fixPlatform(link); setLink(''); }} disabled={!link.trim()} busy={!!busy} />
      </View>
    </Glass>
  );
}

function TrackView({ analysis, track }: { analysis: Analysis; track: Track }) {
  const t = useTheme();
  const m = track.money;
  return (
    <>
      <Glass>
        <Badge text="REAL DATA" color={t.good} fill={t.goodGlass} />
        <Text style={[styles.title, { color: t.ink }]}>{track.title}</Text>
        <Text style={[styles.body, { color: t.ink }]}>by {track.artist}</Text>
        <Text style={[styles.small, { color: t.ink2 }]}>
          {track.release_date ? `Released ${track.release_date}. ` : ''}Read from its {track.service_name} link, checked {track.checked_words}.
        </Text>
        {track.problems.map((p) => <Text key={p} style={[styles.small, { color: t.bad }]}>{p}</Text>)}
      </Glass>

      <Glass>
        <Label>Streams by platform</Label>
        {track.platforms.map((row) => <PlatformLine key={row.platform} row={row} t={t} />)}
      </Glass>

      <Glass>
        <Label>Money</Label>
        {m.actual_total != null ? (
          <View style={styles.rowWrap}>
            <Badge text="ACTUAL" color={t.good} fill={t.goodGlass} />
            <Text style={[styles.figure, tabular, { color: t.ink }]}>{dollars(m.actual_total)}</Text>
            <Text style={[styles.small, { color: t.ink2 }]}>{m.actual_period}</Text>
          </View>
        ) : null}
        {m.estimate_low != null ? (
          <View style={styles.rowWrap}>
            <Badge text="ESTIMATE" color={t.up} fill={t.upGlass} />
            <Text style={[styles.figure, tabular, { color: t.ink }]}>{dollars(m.estimate_low)} to {dollars(m.estimate_high)}</Text>
            <Text style={[styles.small, { color: t.ink2 }]}>{m.estimate_platforms.join(', ')}</Text>
          </View>
        ) : null}
        {m.actual_total == null && m.estimate_low == null ? <Text style={[styles.body, { color: t.ink }]}>No money figure yet: there is no stream count to base one on.</Text> : null}
        <Text style={[styles.small, { color: t.ink2 }]}>{m.note}</Text>
      </Glass>

      <Glass>
        <Label>Day by day</Label>
        <Text style={[styles.body, { color: t.ink }]}>{track.tracking.message}</Text>
        {track.tracking.series.map((s) => (
          <View key={s.name} style={styles.idea}>
            <Text style={[styles.strong, { color: t.ink }]}>{s.name}{s.total != null ? `: ${count(s.total)} in total` : ''}</Text>
            {s.daily.slice(-7).map((d) => (
              <Text key={d.day} style={[styles.small, tabular, { color: t.ink2 }]}>{d.day}: {count(d.value)}{d.averaged ? ' (averaged over a gap)' : ''}</Text>
            ))}
            {s.today_so_far != null ? <Text style={[styles.small, tabular, { color: t.ink2 }]}>Today so far: {count(s.today_so_far)}</Text> : null}
          </View>
        ))}
      </Glass>

      {track.call ? <CallCard call={track.call} t={t} modelNote={analysis.model.note} /> : (
        <Glass>
          <Label>Take off or stagnate</Label>
          <Text style={[styles.body, { color: t.ink }]}>{track.call_status.message}</Text>
          <Text style={[styles.small, tabular, { color: t.ink2 }]}>{track.call_status.have_days} of {track.call_status.need_days} days</Text>
        </Glass>
      )}

      <Ideas title="Ways to earn more" ideas={track.suggestions.growth} t={t} />
      <Ideas title="Ways to reach more people" ideas={track.suggestions.promotion} t={t} />
      {track.suggestions.note ? <Text style={[styles.hint, { color: t.ink2 }]}>{track.suggestions.note}</Text> : null}

      <Rates track={track} t={t} />
      <Correction t={t} />

      <Glass>
        <Label>What a link cannot give</Label>
        {track.unavailable.map((u) => (
          <View key={u.what} style={styles.idea}>
            <Text style={[styles.strong, { color: t.ink }]}>{u.what}</Text>
            <Text style={[styles.small, { color: t.ink2 }]}>{u.why}</Text>
          </View>
        ))}
      </Glass>
    </>
  );
}

function Spark({ values, color }: { values: (number | null)[]; color: string }) {
  const points = values.filter((v): v is number => v != null);
  if (points.length < 2) return null;
  const max = Math.max(...points), min = Math.min(...points), w = 120, h = 30;
  const line = points.map((v, i) => `${(i / (points.length - 1)) * w},${h - 2 - ((v - min) / (max - min || 1)) * (h - 4)}`).join(' ');
  return <Svg width={w} height={h}><Polyline points={line} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" /></Svg>;
}

function SongCard({ song, t }: { song: Song; t: Theme }) {
  const up = song.call?.label === 'take_off';
  return (
    <Glass>
      <View style={styles.rowBetween}>
        <View style={styles.grow}>
          <Text style={[styles.platformName, { color: t.ink }]}>{song.title}</Text>
          {song.artist ? <Text style={[styles.small, { color: t.ink2 }]}>{song.artist} · {song.days} days of data</Text> : <Text style={[styles.small, { color: t.ink2 }]}>{song.days} days of data</Text>}
        </View>
        <Spark values={song.spark} color={up ? t.up : t.flat} />
      </View>
      {song.listeners.has_listeners ? (
        <Text style={[styles.body, tabular, { color: t.ink }]}>{count(song.listeners.avg_7)} a day this week{song.listeners.change_pct != null ? ` (${song.listeners.change_pct > 0 ? '+' : ''}${Math.round(song.listeners.change_pct)}% on the week before)` : ''}</Text>
      ) : null}
      {song.money.has_revenue ? <Text style={[styles.body, tabular, { color: t.ink }]}>{dollars(song.money.revenue_28)} in the last {song.money.span_days} days · {song.money.status.replace(/_/g, ' ')}</Text> : null}
      {song.social.has_posts ? <Text style={[styles.body, tabular, { color: t.ink }]}>{count(song.social.posts_7)} posts this week, {count(song.social.per_post_7)} engagements a post</Text> : null}
      {song.call ? (
        <View style={styles.idea}>
          <View style={styles.rowWrap}>
            <Badge text={up ? 'TAKE OFF' : 'STAGNATE'} color={up ? t.up : t.flat} fill={up ? t.upGlass : t.flatGlass} rim={up ? t.upRim : t.flatRim} />
            <Text style={[styles.small, tabular, { color: t.ink2 }]}>{percent(song.call.probability)} chance of taking off</Text>
          </View>
          <Text style={[styles.small, { color: t.ink }]}>{song.call.headline}</Text>
        </View>
      ) : song.no_call_reason ? <Text style={[styles.small, { color: t.ink2 }]}>{song.no_call_reason}</Text> : null}
    </Glass>
  );
}

/** Daily rows: a sample, pasted data or an export loaded without a link. */
function DataView({ analysis }: { analysis: Analysis }) {
  const t = useTheme();
  const d = analysis.dataset;
  return (
    <>
      <Glass>
        {d.is_sample ? <Badge text="SAMPLE DATA" color={t.up} fill={t.upGlass} /> : <Badge text="YOUR DATA" color={t.good} fill={t.goodGlass} />}
        <Text style={[styles.title, { color: t.ink }]}>{d.name}</Text>
        <Text style={[styles.small, { color: t.ink2 }]}>{d.songs} song{d.songs === 1 ? '' : 's'}{d.first_date ? `, ${d.first_date} to ${d.last_date}` : ''}{d.is_sample ? '. Made-up numbers, for trying Ziqio out.' : ''}</Text>
        {d.notes.map((n) => <Text key={n} style={[styles.small, { color: t.ink2 }]}>{n}</Text>)}
        <View style={[styles.rowBetween, styles.topGap]}>
          <Text style={[styles.body, tabular, { color: t.ink }]}>{dollars(analysis.totals.revenue_28)} revenue</Text>
          <Text style={[styles.body, tabular, { color: t.ink }]}>{count(analysis.totals.listeners_7_avg)} a day</Text>
          <Text style={[styles.body, tabular, { color: t.ink }]}>{count(analysis.totals.posts_7)} posts</Text>
        </View>
      </Glass>
      {analysis.songs.map((song) => <SongCard key={song.title} song={song} t={t} />)}
      <Text style={[styles.hint, { color: t.ink2 }]}>{analysis.model.note}</Text>
    </>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  page: { paddingVertical: 12, gap: 12, paddingBottom: 28 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  rowBetween: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 },
  rowWrap: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginTop: 6 },
  grow: { flex: 1 },
  topGap: { marginTop: 10 },
  start: { alignSelf: 'flex-start', marginTop: 10 },
  hint: { fontSize: 13, lineHeight: 18, paddingHorizontal: 6 },
  title: { fontSize: 26, fontWeight: '700', marginTop: 8 },
  body: { fontSize: 15, lineHeight: 21 },
  small: { fontSize: 13, lineHeight: 18, marginTop: 2 },
  strong: { fontSize: 15, fontWeight: '600' },
  figure: { fontSize: 20, fontWeight: '600', marginTop: 2 },
  platform: { borderTopWidth: StyleSheet.hairlineWidth, paddingVertical: 12, gap: 3 },
  platformName: { fontSize: 18, fontWeight: '700' },
  idea: { marginTop: 10, gap: 2 },
  rateRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 8 },
  rate: { width: 84, minHeight: 40, paddingVertical: 6, textAlign: 'right' },
});
