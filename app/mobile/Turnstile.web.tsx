import { useEffect, useRef, useState } from 'react';
import type { TurnstileProps } from './Turnstile';

type WidgetOptions = {
  sitekey: string;
  action: string;
  appearance: 'always';
  callback: (token: string) => void;
  'expired-callback': () => void;
  'error-callback': () => void;
};

declare global {
  interface Window {
    turnstile?: {
      render: (container: HTMLElement, options: WidgetOptions) => string;
      remove: (widgetId: string) => void;
    };
  }
}

export default function Turnstile({ siteKey, onToken }: TurnstileProps) {
  const container = useRef<HTMLDivElement>(null);
  const [scriptReady, setScriptReady] = useState(() => !!window.turnstile);

  useEffect(() => {
    if (window.turnstile) {
      setScriptReady(true);
      return;
    }
    let script = document.querySelector<HTMLScriptElement>('script[data-museum-turnstile]');
    const onLoad = () => setScriptReady(true);
    if (!script) {
      script = document.createElement('script');
      script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
      script.async = true;
      script.defer = true;
      script.dataset.museumTurnstile = 'true';
      document.head.appendChild(script);
    }
    script.addEventListener('load', onLoad);
    return () => script?.removeEventListener('load', onLoad);
  }, [siteKey]);

  useEffect(() => {
    if (!scriptReady || !container.current || !window.turnstile) return;
    const widgetId = window.turnstile.render(container.current, {
      sitekey: siteKey,
      action: 'museum_chat',
      appearance: 'always',
      callback: onToken,
      'expired-callback': () => onToken(''),
      'error-callback': () => onToken(''),
    });
    return () => window.turnstile?.remove(widgetId);
  }, [onToken, scriptReady, siteKey]);

  return <div ref={container} aria-label="Cloudflare verification" />;
}
