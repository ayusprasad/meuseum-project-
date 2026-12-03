import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import {
  ActivityIndicator, Image, KeyboardAvoidingView, Linking, Platform, Pressable,
  ScrollView, StyleSheet, Text, TextInput, View,
} from 'react-native';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { ApiError, askExhibit, asset, getConfig, getExhibit, origin, parseCode, type Answer, type Exhibit } from './api';
import Storage from './storage';
import Turnstile from './Turnstile';

const colors = { paper: '#f6f4ef', surface: '#fffdf8', ink: '#241f1b', muted: '#5f5a52', green: '#294f44', line: '#ded8cc' };
const fields = [
  ['maker', 'Maker'], ['date', 'Date'], ['material', 'Materials and technique'],
  ['culture', 'Culture or place'], ['dimensions', 'Dimensions'], ['object_type', 'Object type'], ['collection', 'Collection'],
];

function Button({ children, onPress, disabled, secondary }: { children: ReactNode; onPress: () => void; disabled?: boolean; secondary?: boolean }) {
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!disabled }} disabled={disabled} onPress={onPress}
      style={({ pressed }) => [styles.button, secondary && styles.secondary, (disabled || pressed) && styles.dim]}>
      <Text style={[styles.buttonText, secondary && styles.secondaryText]}>{children}</Text>
    </Pressable>
  );
}

function Guide() {
  const [mode, setMode] = useState<'start' | 'scanner' | 'exhibit'>('start');
  const [permission, requestPermission] = useCameraPermissions();
  const [code, setCode] = useState('');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [exhibit, setExhibit] = useState<Exhibit | null>(null);
  const [loading, setLoading] = useState(false);
  const [cached, setCached] = useState(false);
  const [guideMessage, setGuideMessage] = useState('');
  const [photoFailed, setPhotoFailed] = useState(false);
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [turnstileSiteKey, setTurnstileSiteKey] = useState<string | null>(null);
  const [turnstileToken, setTurnstileToken] = useState('');
  const [turnstileReset, setTurnstileReset] = useState(0);
  const [chatMessage, setChatMessage] = useState('');
  const [asking, setAsking] = useState(false);
  const requestVersion = useRef(0);
  const scanLocked = useRef(false);
  const chatLocked = useRef(false);

  useEffect(() => {
    let active = true;
    void getConfig().then((config) => {
      if (active) setTurnstileSiteKey(config.turnstileSiteKey);
    }).catch(() => {
      if (active) setGuideMessage('Security settings could not load. Refresh the page and retry.');
    });
    return () => { active = false; };
  }, []);

  const openExhibit = useCallback(async (raw: string) => {
    const id = parseCode(raw);
    if (!id) {
      setGuideMessage('Use a Museum Guide QR code or enter an exhibit code such as CMA-142560.');
      return;
    }
    if (!origin) {
      setGuideMessage('Set EXPO_PUBLIC_API_URL to the museum server address.');
      return;
    }
    const version = ++requestVersion.current;
    scanLocked.current = true;
    chatLocked.current = false;
    setMode('exhibit');
    setSelectedId(id);
    setLoading(true);
    setCached(false);
    setGuideMessage('');
    setExhibit(null);
    setPhotoFailed(false);
    setQuestion('');
    setAnswer(null);
    setTurnstileToken('');
    setChatMessage('');
    setAsking(false);
    const key = `museum-guide:${origin}:${id}`;
    let stored: Exhibit | null = null;
    try {
      const saved = await Storage.getItem(key);
      const parsed: Exhibit | null = saved ? JSON.parse(saved) : null;
      if (parsed?.exhibit_id === id) stored = parsed;
    } catch {
      // Storage errors should leave the online exhibit usable.
    }
    if (requestVersion.current !== version) return;
    if (stored) setExhibit(stored);
    try {
      const current = await getExhibit(id);
      if (requestVersion.current !== version) return;
      setExhibit(current);
      void Storage.setItem(key, JSON.stringify(current)).catch(() => {});
    } catch (error) {
      if (requestVersion.current !== version) return;
      if (error instanceof ApiError && error.status === 404) {
        setExhibit(null);
        setGuideMessage(`Exhibit ${id} was not found. Check the sign or try a different code.`);
      } else if (stored) {
        setCached(true);
        setGuideMessage('Showing the saved guide. Connect to the museum server to ask a question.');
      } else {
        setGuideMessage('The exhibit could not load. Check your connection and retry.');
      }
    } finally {
      if (requestVersion.current === version) setLoading(false);
    }
  }, []);

  useEffect(() => {
    let mounted = true;
    const listener = Linking.addEventListener('url', ({ url }) => { void openExhibit(url); });
    void Linking.getInitialURL().then((url) => { if (mounted && url && parseCode(url)) void openExhibit(url); });
    return () => { mounted = false; requestVersion.current += 1; listener.remove(); };
  }, [openExhibit]);

  function goHome() {
    requestVersion.current += 1;
    scanLocked.current = false;
    chatLocked.current = false;
    setGuideMessage('');
    setMode('start');
  }

  async function startScan() {
    if (!origin) {
      setGuideMessage('Set EXPO_PUBLIC_API_URL to the museum server address.');
      return;
    }
    if (!permission?.granted && !(await requestPermission()).granted) {
      setGuideMessage('Camera access is unavailable. Enter the exhibit code from the sign.');
      return;
    }
    scanLocked.current = false;
    setGuideMessage('');
    setMode('scanner');
  }

  async function ask() {
    if (!exhibit || !question.trim() || chatLocked.current || (turnstileSiteKey && !turnstileToken)) return;
    chatLocked.current = true;
    const version = requestVersion.current;
    setAnswer(null);
    setChatMessage('Checking the exhibit PDF…');
    setAsking(true);
    try {
      const result = await askExhibit(exhibit.exhibit_id, question.trim(), turnstileToken || undefined);
      if (requestVersion.current !== version) return;
      setAnswer(result);
      setChatMessage('');
    } catch (error) {
      if (requestVersion.current === version) {
        setChatMessage(error instanceof ApiError && error.status === 422
          ? 'Check your question or try a shorter one.'
          : 'The guide could not answer right now. Your question is ready to retry.');
      }
    } finally {
      if (requestVersion.current === version) {
        chatLocked.current = false;
        setAsking(false);
        setTurnstileToken('');
        setTurnstileReset((value) => value + 1);
      }
    }
  }

  function openLink(url: string) {
    void Linking.openURL(url).catch(() => setGuideMessage('This link could not open on your device.'));
  }

  function openCatalogue(url?: string) {
    if (!url) return;
    try {
      const parsed = new URL(url);
      const host = parsed.hostname.toLowerCase();
      const allowed = parsed.protocol === 'https:'
        && (host === 'clevelandart.org' || host.endsWith('.clevelandart.org') || host === 'thewalters.org' || host.endsWith('.thewalters.org'));
      if (allowed) openLink(parsed.href);
    } catch {
      setGuideMessage('This catalogue link is unavailable.');
    }
  }

  const image = asset(exhibit?.image_url);
  const pdf = asset(exhibit?.pdf_url);

  return (
    <SafeAreaView style={styles.safe}>
      <StatusBar style="dark" />
      <View style={styles.header}>
        <Text style={styles.wordmark}>Museum Guide</Text>
        {mode !== 'start' && <Pressable accessibilityRole="button" onPress={goHome} style={styles.headerAction}><Text style={styles.link}>Home</Text></Pressable>}
      </View>
      {mode === 'scanner' ? (
        <View style={styles.scanner}>
          <CameraView facing="back" barcodeScannerSettings={{ barcodeTypes: ['qr'] }} style={styles.camera}
            onBarcodeScanned={({ data }) => {
              if (scanLocked.current) return;
              void openExhibit(data);
            }} />
          <Text style={styles.status} accessibilityLiveRegion="polite">{guideMessage || 'Point the camera at an exhibit QR code.'}</Text>
          <Button onPress={goHome} secondary>Enter a code</Button>
        </View>
      ) : (
        <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
          <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
            {mode === 'start' ? (
              <>
                <Text accessibilityRole="header" style={styles.title}>Open an exhibit</Text>
                <Button onPress={() => { void startScan(); }}>Scan an exhibit QR code</Button>
                <Text style={styles.label}>Exhibit code</Text>
                <TextInput accessibilityLabel="Exhibit code" value={code} onChangeText={setCode} maxLength={300}
                  autoCapitalize="characters" autoCorrect={false} returnKeyType="go" onSubmitEditing={() => { void openExhibit(code); }}
                  placeholder="CMA-142560" placeholderTextColor={colors.muted} style={styles.input} />
                <Button onPress={() => { void openExhibit(code); }} disabled={!code.trim()} secondary>Open exhibit</Button>
              </>
            ) : null}

            {!!guideMessage && <Text accessibilityLiveRegion="polite" style={styles.status}>{guideMessage}</Text>}
            {mode === 'exhibit' && loading && !exhibit ? <ActivityIndicator color={colors.green} accessibilityLabel="Loading exhibit" /> : null}
            {mode === 'exhibit' && !loading && !exhibit && selectedId ? (
              <Button onPress={() => { void openExhibit(selectedId); }} secondary>Retry</Button>
            ) : null}

            {mode === 'exhibit' && exhibit ? (
              <>
                <View style={styles.heading}>
                  <Text style={styles.museum}>{exhibit.museum}</Text>
                  <Text accessibilityRole="header" style={styles.title}>{exhibit.title}</Text>
                  <Text style={styles.status}>{exhibit.exhibit_id}{exhibit.accession_number ? ` · Accession ${exhibit.accession_number}` : ''}</Text>
                </View>
                {image && !photoFailed ? <Image source={{ uri: image }} accessibilityLabel={exhibit.title} resizeMode="contain" style={styles.image} onError={() => setPhotoFailed(true)} /> : null}
                {exhibit.description ? <Text style={styles.body}>{exhibit.description}</Text> : null}
                {fields.map(([key, label]) => {
                  const value = exhibit.fields?.[key];
                  return value ? <View key={key} style={styles.fact}><Text style={styles.label}>{label}</Text><Text style={styles.body}>{value}</Text></View> : null;
                })}
                {pdf ? <Pressable accessibilityRole="link" style={styles.headerAction} onPress={() => openLink(pdf)}><Text style={styles.link}>Read the exhibit PDF ↗</Text></Pressable> : null}
                {exhibit.catalogue_url ? <Pressable accessibilityRole="link" style={styles.headerAction} onPress={() => openCatalogue(exhibit.catalogue_url)}><Text style={styles.link}>Open museum catalogue record ↗</Text></Pressable> : null}

                <View style={styles.chat}>
                  <Text accessibilityRole="header" style={styles.subtitle}>Ask about this exhibit</Text>
                  <TextInput accessibilityLabel="Question" placeholder="What is this exhibit made of?" placeholderTextColor={colors.muted}
                    multiline maxLength={400} value={question} onChangeText={setQuestion} style={[styles.input, styles.question]} />
                  {turnstileSiteKey ? <Turnstile key={turnstileReset} siteKey={turnstileSiteKey} onToken={setTurnstileToken} /> : null}
                  <Button onPress={() => { void ask(); }} disabled={asking || !question.trim() || (!!turnstileSiteKey && !turnstileToken)}>{asking ? 'Checking…' : 'Ask a question'}</Button>
                  {!turnstileSiteKey ? <Text style={styles.status}>Protected by Cloudflare request limits.</Text> : null}
                  {cached ? <Button onPress={() => { void openExhibit(exhibit.exhibit_id); }} secondary>Refresh guide</Button> : null}
                  {!!chatMessage && <Text accessibilityLiveRegion="polite" style={styles.status}>{chatMessage}</Text>}
                  {answer ? (
                    <View style={styles.answer} accessibilityLiveRegion="polite">
                      <Text style={styles.body}>{answer.answer}</Text>
                      {answer.sources.map((source, index) => {
                        const url = asset(source.pdf_url || exhibit.pdf_url, source.page);
                        return Number.isInteger(source.page) && source.page > 0 ? (
                          <View key={`${source.chunk_id}-${index}`} style={styles.source}>
                            {url
                              ? <Pressable accessibilityRole="link" style={styles.headerAction} onPress={() => openLink(url)}><Text style={styles.link}>PDF page {source.page} ↗</Text></Pressable>
                              : <Text style={styles.label}>Profile PDF · page {source.page}{source.section ? ` · ${source.section}` : ''}</Text>}
                            {(source.excerpt || source.text) ? <Text style={styles.status}>{source.excerpt || source.text}</Text> : null}
                          </View>
                        ) : null;
                      })}
                    </View>
                  ) : null}
                </View>
              </>
            ) : null}
          </ScrollView>
        </KeyboardAvoidingView>
      )}
    </SafeAreaView>
  );
}

export default function App() {
  return <SafeAreaProvider><Guide /></SafeAreaProvider>;
}

const serif = Platform.select({ ios: 'Georgia', android: 'serif', default: 'serif' });
const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.paper },
  flex: { flex: 1 },
  header: { minHeight: 58, paddingHorizontal: 20, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderBottomWidth: 1, borderColor: colors.line },
  headerAction: { paddingVertical: 10, minHeight: 44, justifyContent: 'center' },
  wordmark: { color: colors.ink, fontSize: 20, fontFamily: serif, fontWeight: '700' },
  content: { padding: 20, paddingBottom: 42, gap: 14, maxWidth: 700, alignSelf: 'center', width: '100%' },
  heading: { gap: 5 },
  title: { fontFamily: serif, fontSize: 34, color: colors.ink },
  subtitle: { fontFamily: serif, fontSize: 25, color: colors.ink },
  museum: { color: colors.green, fontSize: 13, fontWeight: '700' },
  label: { color: colors.ink, fontWeight: '600', fontSize: 14 },
  body: { color: colors.ink, fontSize: 16, lineHeight: 24 },
  status: { color: colors.muted, fontSize: 14, lineHeight: 21 },
  link: { color: colors.green, textDecorationLine: 'underline', fontSize: 15, fontWeight: '600' },
  button: { minHeight: 48, backgroundColor: colors.green, borderRadius: 7, paddingHorizontal: 14, justifyContent: 'center', alignItems: 'center' },
  buttonText: { fontSize: 16, fontWeight: '600', color: '#fff' },
  secondary: { backgroundColor: 'transparent', borderWidth: 1, borderColor: colors.green },
  secondaryText: { color: colors.green },
  dim: { opacity: 0.6 },
  input: { backgroundColor: colors.surface, borderRadius: 7, borderWidth: 1, borderColor: '#aca597', padding: 11, minHeight: 49, fontSize: 16, color: colors.ink },
  question: { minHeight: 105, textAlignVertical: 'top' },
  image: { width: '100%', height: 320, backgroundColor: '#eae5db', borderRadius: 8 },
  fact: { paddingTop: 9, borderTopWidth: 1, borderTopColor: colors.line },
  chat: { marginTop: 12, padding: 16, gap: 12, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.line, borderRadius: 8 },
  answer: { paddingTop: 12, borderTopColor: colors.line, borderTopWidth: 1, gap: 6 },
  source: { gap: 4 },
  scanner: { flex: 1, padding: 20, gap: 13 },
  camera: { flex: 1, minHeight: 200, overflow: 'hidden', borderRadius: 8 },
});
