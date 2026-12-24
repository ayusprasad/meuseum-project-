module.exports = ({ config }) => {
  const origin = process.env.EXPO_PUBLIC_API_URL || '';
  return {
    ...config,
    name: 'Museum Guide',
    slug: 'museum-qr-guide',
    scheme: 'museumguide',
    orientation: 'portrait',
    version: '0.1.0',
    platforms: ['android', 'ios', 'web'],
    android: { package: 'org.museumguide.exhibits' },
    ios: { bundleIdentifier: 'org.museumguide.exhibits' },
    web: { bundler: 'metro', output: 'single' },
    plugins: [
      ['expo-camera', { cameraPermission: 'Allow Museum Guide to scan folder QR codes.', recordAudioAndroid: false }],
      ['expo-build-properties', { android: { usesCleartextTraffic: origin.startsWith('http://') } }],
    ],
  };
};
