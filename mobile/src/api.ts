import Constants from 'expo-constants';
import { Platform } from 'react-native';

// Ziqio's brain is a Python service on the computer that serves this app. The app reaches it
// through the same address it was loaded from (the dev server passes /__ziqio on to it), so it
// works on the home Wi-Fi and through a tunnel address alike, with nothing to type on the phone.
function findBase(): string | null {
  if (Platform.OS === 'web') return '/__ziqio';
  const from = Constants.expoConfig?.hostUri ?? '';
  const host = (from.match(/^([^/?#]+)/) || [])[1];
  if (!host) return null;
  const local = /^(\d{1,3}\.){3}\d{1,3}(:\d+)?$/.test(host) || host.startsWith('localhost');
  return (local ? 'http://' : 'https://') + host + '/__ziqio';
}

export const base = findBase();

export type Call = { label: string; probability: number; headline: string; reasons: string[]; against: string[] };
export type Song = {
  title: string; artist?: string | null; days: number;
  listeners: { has_listeners: boolean; avg_7?: number | null; change_pct?: number | null };
  money: { has_revenue: boolean; span_days: number; revenue_28?: number | null; net_28?: number | null; status: string };
  social: { has_posts: boolean; posts_7?: number | null; per_post_7?: number | null };
  call?: Call | null; no_call_reason?: string | null; spark: (number | null)[];
};
export type PlatformRow = {
  platform: string; name: string; found: boolean; url?: string | null; match_words: string; item_title: string; item_by: string;
  streams?: number | null; streams_label: string; source_words: string; status: string; extra: { name: string; value: number }[];
  money?: { kind: string } | null; money_words: string; average_per_day?: number | null; published?: string | null;
};
export type Rate = { platform: string; name: string; low: number; high: number };
export type Idea = { title: string; text: string; because: string };
export type Series = { name: string; days: number; daily: { day: string; value: number; averaged: boolean }[]; today_so_far?: number | null; total?: number | null };
export type Track = {
  track_id: number; title: string; artist: string; release_date: string; service_name: string; url: string; checked_words: string;
  platforms: PlatformRow[];
  money: { actual_total?: number | null; actual_period: string; estimate_low?: number | null; estimate_high?: number | null; estimate_platforms: string[]; note: string };
  rates: Rate[];
  tracking: { message: string; series: Series[] };
  spotify?: Song | null; call?: Call | null;
  call_status: { ready: boolean; message: string; have_days: number; need_days: number };
  suggestions: { growth: Idea[]; promotion: Idea[]; note: string };
  unavailable: { what: string; why: string }[];
  problems: string[];
};
export type Analysis = {
  id: string;
  dataset: { name: string; is_sample: boolean; kind: string; songs: number; first_date: string; last_date: string; notes: string[]; ignored_columns: string[] };
  totals: { revenue_28?: number | null; listeners_7_avg?: number | null; listeners_basis?: string; posts_7?: number | null };
  songs: Song[];
  model: { note: string; accuracy?: number | null; songs_test?: number | null };
  read: string[]; suggestions: string[]; track?: Track | null;
};
export type ChatReply = { intent: string; songs: string[]; answer: string; analysis?: Analysis | null; next: string[] };
export type TrackItem = { track_id: number; title: string; artist: string; service_name: string; checked_words: string };
export type Sample = { id: string; name: string; description: string; songs: number };
export type Health = {
  status: string; tracked_songs: number;
  model: { note: string; trained_on?: string; accuracy?: number | null; songs_test?: number | null; label?: string };
  question_model?: { what: string; subjects: number; phrasings_train: number; phrasings_test: number; accuracy_held_out: number; key_word_rules: number; note: string } | null;
};

/** A failure with words fit to show: the backend refused, or could not be reached at all. */
export class ApiError extends Error {
  unreachable: boolean;
  constructor(message: string, unreachable = false) {
    super(message);
    this.unreachable = unreachable;
  }
}

const UNREACHABLE = 'I can\'t reach Ziqio on the computer. It has to be on, awake and online, with Ziqio\'s backend running.';

async function call<T>(path: string, method: 'GET' | 'POST' | 'DELETE' = 'GET', body?: unknown): Promise<T> {
  if (!base) throw new ApiError(UNREACHABLE, true);
  let response: Response;
  try {
    response = await fetch(base + path, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(UNREACHABLE, true);
  }
  const text = await response.text();
  if (!response.ok) {
    let detail = `Ziqio could not do that (error ${response.status}).`;
    try {
      const parsed = JSON.parse(text).detail;
      if (typeof parsed === 'string') detail = parsed;
    } catch {
      // not a JSON reply; keep the general message
    }
    throw new ApiError(detail, response.status === 502);
  }
  return JSON.parse(text) as T;
}

export const api = {
  health: () => call<Health>('/api/health'),
  tracks: () => call<TrackItem[]>('/api/tracks'),
  link: (url: string) => call<Analysis>('/api/link', 'POST', { url }),
  openTrack: (id: number) => call<Analysis>(`/api/tracks/${id}/open`, 'POST'),
  removeTrack: (id: number) => call<{ removed: number }>(`/api/tracks/${id}`, 'DELETE'),
  setPlatform: (id: number, url: string) => call<Analysis>(`/api/tracks/${id}/platform`, 'POST', { url }),
  importData: (data: string, trackId?: number) => call<Analysis>('/api/import', 'POST', { data, track_id: trackId ?? null }),
  setRates: (rates: Record<string, [number, number]>, trackId?: number) => call<Analysis>('/api/rates', 'POST', { rates, track_id: trackId ?? null }),
  samples: () => call<Sample[]>('/api/samples'),
  sample: (id: string) => call<Analysis>('/api/analyze', 'POST', { sample: id }),
  ask: (question: string, analysisId: string | undefined, last: { intent?: string; songs: string[] }, asked: string[]) =>
    call<ChatReply>('/api/chat', 'POST', { question, analysis_id: analysisId ?? null, last_intent: last.intent ?? null, last_songs: last.songs, asked }),
};

export const count = (value?: number | null) => (value == null ? '-' : Math.round(value).toLocaleString('en-US'));
export const dollars = (value?: number | null) =>
  value == null ? '-' : '$' + value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const percent = (value?: number | null) => (value == null ? '-' : Math.round(value * 100) + '%');
