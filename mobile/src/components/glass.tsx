import { BlurView } from 'expo-blur';
import { type ReactNode, useEffect, useState } from 'react';
import {
  ActivityIndicator, Animated, Image, type ImageSourcePropType, Pressable, StyleSheet, Text, TextInput, type TextInputProps,
  useWindowDimensions, View, type ViewStyle,
} from 'react-native';
import Svg, { Circle, Defs, LinearGradient, RadialGradient, Rect, Stop } from 'react-native-svg';

import { useTheme } from '@/theme';

const RADIUS = 24;

/** The page behind the glass: a wash of colour with a few soft glows. It stays put while panes scroll over it. */
export function Backdrop() {
  const t = useTheme();
  const { width, height } = useWindowDimensions();
  const unit = Math.min(width, 560);
  return (
    <View style={[StyleSheet.absoluteFill, styles.untouchable]}>
      <Svg width={width} height={height}>
        <Defs>
          <LinearGradient id="zqWash" x1="0" y1="0" x2="1" y2="1">
            <Stop offset="0" stopColor={t.pageA} />
            <Stop offset="1" stopColor={t.pageB} />
          </LinearGradient>
          {t.orbs.map((orb, i) => (
            <RadialGradient key={i} id={'zqOrb' + i} cx="50%" cy="50%" r="50%">
              <Stop offset="0" stopColor={orb.color} stopOpacity={orb.opacity} />
              <Stop offset="1" stopColor={orb.color} stopOpacity={0} />
            </RadialGradient>
          ))}
        </Defs>
        <Rect x={0} y={0} width={width} height={height} fill="url(#zqWash)" />
        {t.orbs.map((orb, i) => (
          <Circle key={i} cx={orb.x * width} cy={orb.y * height} r={orb.r * unit} fill={'url(#zqOrb' + i + ')'} />
        ))}
      </Svg>
    </View>
  );
}

/** A pane of frosted glass: blurred, faintly tinted, with a soft rim, a top highlight and a shadow. */
export function Glass({ children, style, tint, pad = 16, radius = RADIUS }: { children?: ReactNode; style?: ViewStyle | ViewStyle[]; tint?: string; pad?: number; radius?: number }) {
  const t = useTheme();
  return (
    <View style={[{ borderRadius: radius, borderCurve: 'continuous', boxShadow: t.lift }, style]}>
      <BlurView tint={t.blurTint} intensity={55} style={[styles.pane, { borderRadius: radius, borderColor: t.rim }]}>
        <View style={[StyleSheet.absoluteFill, styles.untouchable, { backgroundColor: tint ?? t.glass }]} />
        <View style={[styles.shine, styles.untouchable, { backgroundColor: t.shine, left: radius, right: radius }]} />
        <View style={{ padding: pad }}>{children}</View>
      </BlurView>
    </View>
  );
}

/** A small label in a capsule, such as REAL DATA or ESTIMATE. */
export function Badge({ text, color, fill, rim }: { text: string; color: string; fill: string; rim?: string }) {
  return (
    <View style={[styles.badge, { backgroundColor: fill, borderColor: rim ?? color }]}>
      <Text style={[styles.badgeText, { color }]}>{text}</Text>
    </View>
  );
}

export function Button({ label, onPress, kind = 'glass', busy, disabled, small, style, testID }: {
  label: string; onPress: () => void; kind?: 'glass' | 'main'; busy?: boolean; disabled?: boolean; small?: boolean; style?: ViewStyle; testID?: string;
}) {
  const t = useTheme();
  const main = kind === 'main';
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: !!disabled || !!busy, busy: !!busy }}
      disabled={disabled || busy}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button, small && styles.buttonSmall,
        { backgroundColor: main ? t.up : t.glassStrong, borderColor: main ? t.upRim : t.rim, opacity: disabled ? 0.45 : pressed ? 0.7 : 1 },
        style,
      ]}>
      {busy ? <ActivityIndicator color={main ? t.onAccent : t.ink} /> : (
        <Text style={[styles.buttonLabel, small && { fontSize: 14 }, { color: main ? t.onAccent : t.ink }]}>{label}</Text>
      )}
    </Pressable>
  );
}

/** A text box set into the glass. */
export function Field(props: TextInputProps) {
  const t = useTheme();
  return (
    <TextInput
      placeholderTextColor={t.ink3}
      autoCapitalize="none"
      autoCorrect={false}
      {...props}
      style={[styles.field, { color: t.ink, backgroundColor: t.glassFaint, borderColor: t.hairline }, props.style]}
    />
  );
}

/** Tabs as a glass capsule with the chosen one raised. */
export function Segments<T extends string>({ options, value, onChange }: { options: { value: T; label: string }[]; value: T; onChange: (v: T) => void }) {
  const t = useTheme();
  return (
    <View accessibilityRole="tablist" style={[styles.track, { backgroundColor: t.glassFaint, borderColor: t.rim }]}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <Pressable
            key={o.value}
            testID={'tab-' + o.value}
            accessibilityRole="tab"
            accessibilityState={{ selected: on }}
            onPress={() => onChange(o.value)}
            style={[styles.segment, on && { backgroundColor: t.glassStrong, borderColor: t.rim, boxShadow: t.lift }]}>
            <Text style={[styles.segmentLabel, { color: on ? t.ink : t.ink2 }]}>{o.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/** A small heading inside a pane. */
export function Label({ children }: { children: ReactNode }) {
  const t = useTheme();
  return <Text style={[styles.label, { color: t.ink3, borderBottomColor: t.hairline }]}>{children}</Text>;
}

/** The opening screen: the app's name, with its logo, for a moment when the app is opened. */
export function Opening({ name, logo }: { name: string; logo?: ImageSourcePropType }) {
  const t = useTheme();
  const [opacity] = useState(() => new Animated.Value(1));
  const [gone, setGone] = useState(false);
  useEffect(() => {
    const fade = Animated.timing(opacity, { toValue: 0, duration: 450, delay: 1500, useNativeDriver: true });
    fade.start(({ finished }) => {
      if (finished) setGone(true);
    });
    return () => fade.stop();
  }, [opacity]);
  if (gone) return null;
  return (
    <Animated.View accessible accessibilityLabel={name} style={[StyleSheet.absoluteFill, styles.opening, { backgroundColor: t.pageA, opacity }]}>
      {logo ? <Image source={logo} style={styles.openingLogo} /> : null}
      <Text style={[styles.openingName, { color: t.ink }]}>{name}</Text>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  untouchable: { pointerEvents: 'none' },
  pane: { borderCurve: 'continuous', borderWidth: 1, overflow: 'hidden' },
  shine: { position: 'absolute', top: 0, height: 1 },
  badge: { alignSelf: 'flex-start', borderWidth: 1, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 3 },
  badgeText: { fontSize: 11, fontWeight: '700', letterSpacing: 1.2 },
  button: { minHeight: 46, paddingHorizontal: 18, borderRadius: 999, borderWidth: 1, alignItems: 'center', justifyContent: 'center' },
  buttonSmall: { minHeight: 36, paddingHorizontal: 14 },
  buttonLabel: { fontSize: 16, fontWeight: '600' },
  field: { minHeight: 46, borderRadius: 16, borderCurve: 'continuous', borderWidth: 1, paddingHorizontal: 14, paddingVertical: 10, fontSize: 16 },
  track: { flexDirection: 'row', borderRadius: 999, borderWidth: 1, padding: 4, gap: 4 },
  segment: { flex: 1, minHeight: 40, borderRadius: 999, borderWidth: 1, borderColor: 'transparent', alignItems: 'center', justifyContent: 'center' },
  segmentLabel: { fontSize: 15, fontWeight: '600' },
  label: { fontSize: 12, fontWeight: '600', letterSpacing: 1.3, textTransform: 'uppercase', paddingBottom: 8, marginBottom: 10, borderBottomWidth: StyleSheet.hairlineWidth },
  opening: { alignItems: 'center', justifyContent: 'center', gap: 18 },
  openingLogo: { width: 112, height: 112, borderRadius: 26 },
  openingName: { fontSize: 40, fontWeight: '700', letterSpacing: 0.3 },
});
