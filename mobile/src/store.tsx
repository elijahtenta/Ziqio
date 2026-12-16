import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from 'react';

import { type Analysis, api, ApiError, type Health, type Sample, type TrackItem } from '@/api';

export type Message = { from: 'you' | 'ziqio' | 'problem'; text: string };
export type Tab = 'chat' | 'song' | 'data';

const WELCOME =
  'I\'m Ziqio. Paste a song link here (YouTube, YouTube Music, Spotify, Apple Music, SoundCloud or Deezer) and I will read ' +
  'its real numbers: streams on each platform, what it has earned or an estimate, how its plays move, and what could grow it. ' +
  'I answer from the song data you give me. I am not a general chatbot.';

type Store = {
  tab: Tab; setTab: (t: Tab) => void;
  analysis: Analysis | null; tracks: TrackItem[]; samples: Sample[]; health: Health | null;
  online: boolean | null; busy: string | null; problem: string | null;
  messages: Message[]; next: string[];
  ask: (question: string) => Promise<void>;
  loadLink: (url: string) => Promise<void>;
  openTrack: (id: number) => Promise<void>;
  removeTrack: (id: number) => Promise<void>;
  fixPlatform: (url: string) => Promise<void>;
  importData: (data: string) => Promise<boolean>;
  setRates: (rates: Record<string, [number, number]>) => Promise<void>;
  loadSample: (id: string) => Promise<void>;
  refresh: () => Promise<void>;
};

const Context = createContext<Store | null>(null);

export function useStore(): Store {
  const store = useContext(Context);
  if (!store) throw new Error('useStore outside its provider');
  return store;
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [tab, setTab] = useState<Tab>('chat');
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [tracks, setTracks] = useState<TrackItem[]>([]);
  const [samples, setSamples] = useState<Sample[]>([]);
  const [health, setHealth] = useState<Health | null>(null);
  const [online, setOnline] = useState<boolean | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([{ from: 'ziqio', text: WELCOME }]);
  const [next, setNext] = useState<string[]>([]);
  // The thread of the conversation: what the last answer was about, and what has been covered.
  const [last, setLast] = useState<{ intent?: string; songs: string[] }>({ songs: [] });
  const [asked, setAsked] = useState<string[]>([]);

  const say = (message: Message) => setMessages((now) => [...now, message]);

  const failed = useCallback((error: unknown) => {
    const text = error instanceof Error ? error.message : String(error);
    if (error instanceof ApiError && error.unreachable) setOnline(false);
    setProblem(text);
    return text;
  }, []);

  /** A freshly loaded song or dataset: show it, say its read in the chat, and start a new thread. */
  const took = useCallback((loaded: Analysis, announce = true) => {
    setAnalysis(loaded);
    setOnline(true);
    setProblem(null);
    setLast({ songs: [] });
    setAsked([]);
    setNext(loaded.suggestions.slice(0, 3));
    if (announce && loaded.read.length) setMessages((now) => [...now, { from: 'ziqio', text: loaded.read.join('\n\n') }]);
  }, []);

  const run = useCallback(async (words: string, work: () => Promise<Analysis>, announce = true): Promise<boolean> => {
    setBusy(words);
    setProblem(null);
    try {
      took(await work(), announce);
      api.tracks().then(setTracks, () => undefined);
      return true;
    } catch (error) {
      failed(error);
      return false;
    } finally {
      setBusy(null);
    }
  }, [failed, took]);

  const refresh = useCallback(async () => {
    try {
      const [h, t, s] = await Promise.all([api.health(), api.tracks(), api.samples()]);
      setHealth(h);
      setTracks(t);
      setSamples(s);
      setOnline(true);
      return;
    } catch (error) {
      failed(error);
    }
  }, [failed]);

  // On opening: check the backend and bring back the song that was open last, if there is one.
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [h, t, s] = await Promise.all([api.health(), api.tracks(), api.samples()]);
        if (!alive) return;
        setHealth(h);
        setTracks(t);
        setSamples(s);
        setOnline(true);
        if (t.length) {
          setBusy('Reading its counters…');
          const loaded = await api.openTrack(t[0].track_id);
          if (alive) took(loaded);
        }
      } catch (error) {
        if (alive) failed(error);
      } finally {
        if (alive) setBusy(null);
      }
    })();
    return () => {
      alive = false;
    };
  }, [failed, took]);

  const ask = useCallback(async (question: string) => {
    const text = question.trim();
    if (!text || busy) return;
    say({ from: 'you', text });
    setBusy(/https?:\/\//i.test(text) ? 'Reading the song\'s public pages…' : 'Reading the numbers…');
    setProblem(null);
    try {
      const reply = await api.ask(text, analysis?.id, last, asked);
      setOnline(true);
      if (reply.analysis) {
        setAnalysis(reply.analysis);
        api.tracks().then(setTracks, () => undefined);
      }
      say({ from: 'ziqio', text: reply.answer });
      setNext(reply.next ?? []);
      const fresh = reply.intent === 'link' || reply.intent === 'correction';
      setLast(fresh ? { songs: [] } : { intent: reply.intent, songs: reply.songs });
      setAsked((now) => (fresh ? [] : now.includes(reply.intent) ? now : [...now, reply.intent]));
    } catch (error) {
      say({ from: 'problem', text: failed(error) });
    } finally {
      setBusy(null);
    }
  }, [analysis, asked, busy, failed, last]);

  const store = useMemo<Store>(() => ({
    tab, setTab, analysis, tracks, samples, health, online, busy, problem, messages, next,
    ask,
    loadLink: async (url) => { await run('Reading the song\'s public pages…', () => api.link(url.trim())); },
    openTrack: async (id) => { await run('Reading its counters…', () => api.openTrack(id)); },
    removeTrack: async (id) => {
      try {
        await api.removeTrack(id);
        setTracks((now) => now.filter((t) => t.track_id !== id));
        if (analysis?.track?.track_id === id) setAnalysis(null);
      } catch (error) {
        failed(error);
      }
    },
    fixPlatform: async (url) => {
      const id = analysis?.track?.track_id;
      if (id == null) { setProblem('Load a song from its link first.'); return; }
      await run('Reading that page…', () => api.setPlatform(id, url.trim()), false);
    },
    importData: (data) => run('Reading your file…', () => api.importData(data, analysis?.track?.track_id)),
    setRates: async (rates) => { await run('Working out the estimates again…', () => api.setRates(rates, analysis?.track?.track_id), false); },
    loadSample: async (id) => { await run('Loading the sample…', () => api.sample(id)); },
    refresh,
  }), [tab, analysis, tracks, samples, health, online, busy, problem, messages, next, ask, run, failed, refresh]);

  return <Context.Provider value={store}>{children}</Context.Provider>;
}
