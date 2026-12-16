import { type ComponentRef, useEffect, useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { Button, Field, Glass } from '@/components/glass';
import { useStore } from '@/store';
import { useTheme } from '@/theme';

/** The conversation: what you asked, what Ziqio answered, and a few questions worth asking next. */
export function Chat() {
  const t = useTheme();
  const { messages, next, busy, ask, analysis } = useStore();
  const [draft, setDraft] = useState('');
  const list = useRef<ComponentRef<typeof ScrollView>>(null);

  useEffect(() => {
    const timer = setTimeout(() => list.current?.scrollToEnd({ animated: true }), 60);
    return () => clearTimeout(timer);
  }, [messages.length, busy]);

  const send = (text: string) => {
    if (!text.trim() || busy) return;
    setDraft('');
    ask(text);
  };

  return (
    <View style={styles.fill}>
      <ScrollView ref={list} style={styles.fill} contentContainerStyle={styles.list} keyboardShouldPersistTaps="handled">
        {messages.map((m, i) => (
          <View key={i} style={[styles.bubbleRow, m.from === 'you' && styles.mineRow]}>
            <Glass
              pad={12}
              radius={20}
              tint={m.from === 'you' ? t.mine : m.from === 'problem' ? t.upGlass : undefined}
              style={styles.bubble}>
              <Text selectable style={[styles.text, { color: t.ink }]}>{m.text}</Text>
            </Glass>
          </View>
        ))}
        {busy ? <Text testID="busy" style={[styles.busy, { color: t.ink2 }]}>{busy}</Text> : null}
        {!busy && next.length ? (
          <View style={styles.chips}>
            {next.map((question) => (
              <Pressable
                key={question}
                accessibilityRole="button"
                onPress={() => send(question)}
                style={({ pressed }) => [styles.chip, { backgroundColor: t.glassStrong, borderColor: t.rim, opacity: pressed ? 0.7 : 1 }]}>
                <Text style={[styles.chipText, { color: t.ink }]}>{question}</Text>
              </Pressable>
            ))}
          </View>
        ) : null}
      </ScrollView>
      <Glass pad={8} radius={28} style={styles.composer}>
        <View style={styles.composerRow}>
          <Field
            testID="chat-input"
            value={draft}
            onChangeText={setDraft}
            placeholder={analysis ? 'Ask about this song, or paste a link' : 'Paste a song link, or ask what I can do'}
            onSubmitEditing={() => send(draft)}
            returnKeyType="send"
            submitBehavior="submit"
            style={styles.input}
          />
          <Button testID="chat-send" label="Send" kind="main" small onPress={() => send(draft)} disabled={!draft.trim() || !!busy} />
        </View>
      </Glass>
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  list: { paddingVertical: 12, gap: 10 },
  bubbleRow: { flexDirection: 'row', paddingRight: 36 },
  mineRow: { justifyContent: 'flex-end', paddingRight: 0, paddingLeft: 36 },
  bubble: { maxWidth: '100%', flexShrink: 1 },
  text: { fontSize: 16, lineHeight: 23 },
  busy: { fontSize: 14, paddingHorizontal: 8 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, paddingTop: 2 },
  chip: { borderWidth: 1, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 9 },
  chipText: { fontSize: 14, fontWeight: '500' },
  composer: { marginTop: 6 },
  composerRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  input: { flex: 1, borderRadius: 22 },
});
