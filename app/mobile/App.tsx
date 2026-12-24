import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import {
  ActivityIndicator, Image, KeyboardAvoidingView, Linking, Platform, Pressable,
  ScrollView, StyleSheet, Text, TextInput, View,
} from 'react-native';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { ApiError, askFolder, picture, getConfig, getFolder, offlineFolder, origin, parseCode, type Answer, type Folder } from './api';
import Storage from './storage';
import Turnstile from './Turnstile';

const colors = { paper: '#f6f4ef', surface: '#fffdf8', ink: '#241f1b', muted: '#5f5a52', green: '#294f44', line: '#ded8cc' };

function Button({ children, onPress, disabled, secondary }: { children: ReactNode; onPress: () => void; disabled?: boolean; secondary?: boolean }) {
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!disabled }} disabled={disabled} onPress={onPress}
      style={({ pressed }) => [styles.button, secondary && styles.secondary, (disabled || pressed) && styles.dim]}>
      <Text style={[styles.buttonText, secondary && styles.secondaryText]}>{children}</Text>
    </Pressable>
  );
}

function Guide() {
  const [mode, setMode] = useState<'start' | 'scanner' | 'folder'>('start');
  const [permission, requestPermission] = useCameraPermissions();
  const [code, setCode] = useState('');
  const [selectedToken, setSelectedToken] = useState<string | null>(null);
  const [folder, setFolder] = useState<Folder | null>(null);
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
  const previous = useRef<string | undefined>(undefined);

  useEffect(() => {
    let active = true;
    void getConfig().then((config) => {
      if (active) setTurnstileSiteKey(config.turnstileSiteKey);
    }).catch(() => {
      if (active) setGuideMessage('Security settings could not load. Refresh the page and retry.');
    });
    return () => { active = false; };
  }, []);

  const openFolder = useCallback(async (raw: string) => {
    const token = parseCode(raw);
    if (!token) {
      setGuideMessage('Scan a folder QR code or paste the folder link or token.');
      return;
    }
    if (!origin) {
      setGuideMessage('Set EXPO_PUBLIC_API_URL to the museum server address.');
      return;
    }
    const version = ++requestVersion.current;
    scanLocked.current = true;
    chatLocked.current = false;
    setMode('folder');
    setSelectedToken(token);
    setLoading(true);
    setCached(false);
    setGuideMessage('');
    setFolder(null);
    setPhotoFailed(false);
    setQuestion('');
    previous.current = undefined;
    setAnswer(null);
    setTurnstileToken('');
    setChatMessage('');
    setAsking(false);
    const key = `museum-folder:${origin}:${token}`;
    let stored: Folder | null = null;
    try {
      const saved = await Storage.getItem(key);
      const parsed: Folder | null = saved ? JSON.parse(saved) : null;
      if (parsed?.folder_id && parsed.display_name) stored = offlineFolder(parsed);
    } catch {
      // Storage errors should leave the online folder usable.
    }
    if (requestVersion.current !== version) return;
    try {
      const current = await getFolder(token);
      if (requestVersion.current !== version) return;
      setFolder(current);
      void Storage.setItem(key, JSON.stringify(offlineFolder(current))).catch(() => {});
    } catch (error) {
      if (requestVersion.current !== version) return;
      if (error instanceof ApiError && [400, 404, 422].includes(error.status)) {
        void Storage.setItem(key, '').catch(() => {});
        setFolder(null);
        setGuideMessage('This folder code is invalid or has expired. Try another code.');
      } else if (stored) {
        setFolder(stored);
        setCached(true);
        setGuideMessage('Showing the saved guide. Connect to the museum server to ask a question.');
      } else {
        setGuideMessage('The folder could not load. Check your connection and retry.');
      }
    } finally {
      if (requestVersion.current === version) setLoading(false);
    }
  }, []);

  useEffect(() => {
    let mounted = true;
    const listener = Linking.addEventListener('url', ({ url }) => { void openFolder(url); });
    void Linking.getInitialURL().then((url) => { if (mounted && url && parseCode(url)) void openFolder(url); });
    return () => { mounted = false; requestVersion.current += 1; listener.remove(); };
  }, [openFolder]);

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
    if (Platform.OS === 'web' && !window.isSecureContext) {
      setGuideMessage('Live scanning needs a trusted HTTPS connection. Paste the folder link or code here.');
      return;
    }
    try {
      if (!permission?.granted && !(await requestPermission()).granted) {
        setGuideMessage('Camera access is unavailable. Enter the folder code from the sign.');
        return;
      }
    } catch {
      setGuideMessage('Camera access is unavailable. Enter the folder code from the sign.');
      return;
    }
    scanLocked.current = false;
    setGuideMessage('');
    setMode('scanner');
  }

  async function ask() {
    if (cached || !folder || !question.trim() || chatLocked.current || (turnstileSiteKey && !turnstileToken)) return;
    chatLocked.current = true;
    const version = requestVersion.current;
    setAnswer(null);
    setChatMessage('Checking the folder documents…');
    setAsking(true);
    try {
      const result = await askFolder(folder.folder_id, question.trim(), turnstileToken || undefined, previous.current);
      if (requestVersion.current !== version) return;
      previous.current = question.trim();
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

  const image = picture(folder);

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
              void openFolder(data);
            }} />
          <Text style={styles.status} accessibilityLiveRegion="polite">{guideMessage || 'Point the camera at a folder QR code.'}</Text>
          <Button onPress={goHome} secondary>Enter a code</Button>
        </View>
      ) : (
        <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
          <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
            {mode === 'start' ? (
              <>
                <Text accessibilityRole="header" style={styles.title}>Open a folder</Text>
                <Button onPress={() => { void startScan(); }}>Scan a folder QR code</Button>
                <Text style={styles.label}>Folder code</Text>
                <TextInput accessibilityLabel="Folder code" value={code} onChangeText={setCode} maxLength={300}
                  autoCapitalize="none" autoCorrect={false} returnKeyType="go" onSubmitEditing={() => { void openFolder(code); }}
                  placeholder="Paste a folder link or token" placeholderTextColor={colors.muted} style={styles.input} />
                <Button onPress={() => { void openFolder(code); }} disabled={!code.trim()} secondary>Open folder</Button>
              </>
            ) : null}

            {!!guideMessage && <Text accessibilityLiveRegion="polite" style={styles.status}>{guideMessage}</Text>}
            {mode === 'folder' && loading && !folder ? <ActivityIndicator color={colors.green} accessibilityLabel="Loading folder" /> : null}
            {mode === 'folder' && !loading && !folder && selectedToken ? (
              <Button onPress={() => { void openFolder(selectedToken); }} secondary>Retry</Button>
            ) : null}

            {mode === 'folder' && folder ? (
              <>
                <View style={styles.heading}>
                  <Text style={styles.museum}>{folder.folder_name}</Text>
                  <Text accessibilityRole="header" style={styles.title}>{folder.display_name}</Text>
                </View>
                {image && !photoFailed
                  ? <Image source={{ uri: image }} accessibilityLabel={folder.display_name} resizeMode="contain" style={styles.image} onError={() => setPhotoFailed(true)} />
                  : <Text style={styles.noPicture}>No picture available</Text>}
                {!cached && folder.description ? <Text style={styles.body}>{folder.description}</Text> : null}

                <View style={styles.chat}>
                  <Text accessibilityRole="header" style={styles.subtitle}>Ask about this artifact</Text>
                  <TextInput accessibilityLabel="Question" placeholder="What is this artifact made of?" placeholderTextColor={colors.muted}
                    multiline maxLength={400} value={question} onChangeText={setQuestion} style={[styles.input, styles.question]} />
                  {turnstileSiteKey ? <Turnstile key={turnstileReset} siteKey={turnstileSiteKey} onToken={setTurnstileToken} /> : null}
                  <Button onPress={() => { void ask(); }} disabled={cached || asking || !question.trim() || (!!turnstileSiteKey && !turnstileToken)}>{asking ? 'Checking…' : 'Ask a question'}</Button>
                  {!turnstileSiteKey ? <Text style={styles.status}>Answers are checked against the approved documents in this folder.</Text> : null}
                  {cached && selectedToken ? <Button onPress={() => { void openFolder(selectedToken); }} secondary>Refresh guide</Button> : null}
                  {!!chatMessage && <Text accessibilityLiveRegion="polite" style={styles.status}>{chatMessage}</Text>}
                  {answer ? (
                    <View style={styles.answer} accessibilityLiveRegion="polite">
                      <Text style={answer.outcome === 'answered' ? styles.body : styles.status}>{answer.answer}</Text>
                      {answer.sources.length > 0 && <Text style={styles.label}>Sources</Text>}
                      {answer.sources.map((source, index) => (
                        <View key={`${source.doc_id}-${source.page}-${index}`} style={styles.source}>
                          <Text style={styles.label}>{source.doc_name} · {source.doc_id} · page {source.page}</Text>
                          {source.text ? <Text style={styles.status}>{source.text}</Text> : null}
                        </View>
                      ))}
                    </View>
                  ) : null}
                </View>
                {Object.entries(folder.details ?? {}).map(([key, value]) =>
                  value ? <View key={key} style={styles.fact}><Text style={styles.label}>{key}</Text><Text style={styles.body}>{value}</Text></View> : null)}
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
  noPicture: { textAlign: 'center', padding: 24, borderRadius: 8, color: colors.muted, backgroundColor: '#eae5db' },
  fact: { paddingTop: 9, borderTopWidth: 1, borderTopColor: colors.line },
  chat: { marginTop: 12, padding: 16, gap: 12, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.line, borderRadius: 8 },
  answer: { paddingTop: 12, borderTopColor: colors.line, borderTopWidth: 1, gap: 6 },
  source: { gap: 4 },
  scanner: { flex: 1, padding: 20, gap: 13 },
  camera: { flex: 1, minHeight: 200, overflow: 'hidden', borderRadius: 8 },
});
