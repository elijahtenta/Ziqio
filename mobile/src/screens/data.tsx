import * as DocumentPicker from 'expo-document-picker';
import { File } from 'expo-file-system';
import { useState } from 'react';
import { Platform, ScrollView, StyleSheet, Text, View } from 'react-native';

import { percent } from '@/api';
import { Badge, Button, Field, Glass, Label } from '@/components/glass';
import { useStore } from '@/store';
import { useTheme } from '@/theme';

/** Songs being tracked, imports of your own exports, samples, and what Ziqio's models are. */
export function DataScreen() {
  const t = useTheme();
  const { tracks, samples, health, analysis, busy, problem, online, openTrack, removeTrack, importData, loadSample, refresh, setTab } = useStore();
  const [pasted, setPasted] = useState('');
  const [note, setNote] = useState<string | null>(null);
  const open = analysis?.track;

  const send = async (text: string) => {
    setNote(null);
    if (await importData(text)) {
      setPasted('');
      setNote('Read. The song screen now shows it.');
      setTab('song');
    }
  };

  const pick = async () => {
    setNote(null);
    try {
      const result = await DocumentPicker.getDocumentAsync({ type: ['text/*', 'public.comma-separated-values-text', 'application/json', '*/*'], copyToCacheDirectory: true });
      if (result.canceled) return;
      const asset = result.assets[0];
      const text = Platform.OS === 'web' && asset.file ? await asset.file.text() : await new File(asset.uri).text();
      await send(text);
    } catch (error) {
      setNote('That file could not be read: ' + (error instanceof Error ? error.message : String(error)));
    }
  };

  return (
    <ScrollView style={styles.fill} contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
      {online === false ? (
        <Glass tint={t.upGlass}>
          <Text style={[styles.body, { color: t.ink }]}>{problem ?? 'Ziqio on the computer cannot be reached.'}</Text>
          <Button label="Try again" small onPress={refresh} style={styles.start} />
        </Glass>
      ) : null}

      <Glass>
        <Label>Songs you are tracking</Label>
        {tracks.length === 0 ? <Text style={[styles.body, { color: t.ink2 }]}>None yet. Paste a song link on the Song tab or in the chat.</Text> : null}
        {tracks.map((track) => (
          <View key={track.track_id} style={[styles.item, { borderTopColor: t.hairline }]}>
            <View style={styles.grow}>
              <Text style={[styles.strong, { color: t.ink }]}>{track.title}</Text>
              <Text style={[styles.small, { color: t.ink2 }]}>{track.artist} · {track.service_name} link · checked {track.checked_words || 'not yet'}</Text>
            </View>
            <Button label={open?.track_id === track.track_id ? 'Open' : 'Open'} small onPress={() => { openTrack(track.track_id); setTab('song'); }} busy={!!busy} />
            <Button label="Remove" small onPress={() => removeTrack(track.track_id)} />
          </View>
        ))}
        <Text style={[styles.small, { color: t.ink2 }]}>Tracked songs are read again every few hours while Ziqio runs on the computer, which is what builds day-by-day numbers.</Text>
      </Glass>

      <Glass>
        <Label>Import your own exports</Label>
        <Text style={[styles.body, { color: t.ink }]}>
          {open ? `For “${open.title}”: ` : ''}a Spotify for Artists timeline (date, streams, listeners, followers) gives real Spotify numbers; a distributor royalty report gives real earnings. Daily rows of your own also work.
        </Text>
        {!open ? <Text style={[styles.small, { color: t.ink2 }]}>A royalty report needs a song loaded from its link first, so Ziqio knows whose rows to read.</Text> : null}
        <Button testID="pick-file" label="Choose a file" small onPress={pick} busy={!!busy} style={styles.start} />
        <Field testID="paste-data" value={pasted} onChangeText={setPasted} placeholder="…or paste the file's text here" multiline style={styles.paste} />
        <Button testID="import-pasted" label="Read what I pasted" small onPress={() => send(pasted)} disabled={!pasted.trim()} busy={!!busy} style={styles.start} />
        {note ? <Text style={[styles.small, { color: t.ink2 }]}>{note}</Text> : null}
        {problem && online !== false ? <Text style={[styles.small, { color: t.bad }]}>{problem}</Text> : null}
      </Glass>

      <Glass>
        <Label>Samples</Label>
        <Text style={[styles.small, { color: t.ink2 }]}>Made-up songs for trying Ziqio out. They are always marked as samples and never shown in answer to a link.</Text>
        {samples.map((sample) => (
          <View key={sample.id} style={[styles.item, { borderTopColor: t.hairline }]}>
            <View style={styles.grow}>
              <Badge text="SAMPLE DATA" color={t.up} fill={t.upGlass} />
              <Text style={[styles.strong, { color: t.ink }]}>{sample.name}</Text>
              <Text style={[styles.small, { color: t.ink2 }]}>{sample.description}</Text>
            </View>
            <Button label="Load" small onPress={() => { loadSample(sample.id); setTab('song'); }} busy={!!busy} />
          </View>
        ))}
      </Glass>

      <Glass>
        <Label>What Ziqio is</Label>
        <Text style={[styles.body, { color: t.ink }]}>
          Ziqio is a song analyst with its own trained models, built in Python. It reads real numbers for a song, works out what they mean, and answers questions about them. It is not a general chatbot: it does not answer questions outside the song data you give it.
        </Text>
        {health?.question_model ? (
          <View style={styles.model}>
            <Text style={[styles.strong, { color: t.ink }]}>Understanding questions</Text>
            <Text style={[styles.small, { color: t.ink2 }]}>
              Ziqio&apos;s own model reads which of {health.question_model.subjects} subjects a question is about. On {health.question_model.phrasings_test} wordings it never saw in training it was right {percent(health.question_model.accuracy_held_out)} of the time; key-word matching alone got {percent(health.question_model.key_word_rules)}. All of those wordings were written for this app, so real questions will be harder.
            </Text>
          </View>
        ) : null}
        {health ? (
          <View style={styles.model}>
            <Text style={[styles.strong, { color: t.ink }]}>Take off or stagnate</Text>
            <Text style={[styles.small, { color: t.ink2 }]}>
              {health.model.note}{health.model.accuracy != null ? ` On held-out simulated songs it was right ${percent(health.model.accuracy)} of the time.` : ''}
            </Text>
          </View>
        ) : null}
      </Glass>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  page: { paddingVertical: 12, gap: 12, paddingBottom: 28 },
  grow: { flex: 1 },
  start: { alignSelf: 'flex-start', marginTop: 10 },
  item: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 10, borderTopWidth: StyleSheet.hairlineWidth, marginTop: 6 },
  body: { fontSize: 15, lineHeight: 21 },
  small: { fontSize: 13, lineHeight: 18, marginTop: 2 },
  strong: { fontSize: 15, fontWeight: '600', marginTop: 2 },
  paste: { minHeight: 96, marginTop: 10, textAlignVertical: 'top' },
  model: { marginTop: 10 },
});
