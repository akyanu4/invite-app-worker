import React, { useEffect, useRef } from 'react';

declare global {
  interface Window {
    google?: any;
  }
}

let loading: Promise<void> | null = null;
function loadGoogle(): Promise<void> {
  if (window.google?.accounts?.id) return Promise.resolve();
  if (!loading) {
    loading = new Promise((ok, no) => {
      const el = document.createElement('script');
      el.src = 'https://accounts.google.com/gsi/client';
      el.async = true;
      el.onload = () => ok();
      el.onerror = () => {
        loading = null;
        no(new Error('Could not load Google sign-in'));
      };
      document.head.appendChild(el);
    });
  }
  return loading;
}

/** Google's own "Continue with Google" button; hands back the ID token it signs. */
export function GoogleButton(props: { clientId: string; onCredential: (idToken: string) => void }) {
  const box = useRef<HTMLDivElement | null>(null);
  const cb = useRef(props.onCredential);
  cb.current = props.onCredential;
  useEffect(() => {
    let gone = false;
    loadGoogle()
      .then(() => {
        if (gone || !box.current) return;
        window.google.accounts.id.initialize({
          client_id: props.clientId,
          callback: (r: { credential?: string }) => r.credential && cb.current(r.credential),
        });
        window.google.accounts.id.renderButton(box.current, {
          type: 'standard',
          theme: 'outline',
          size: 'large',
          text: 'continue_with',
          shape: 'pill',
          width: 300,
        });
      })
      .catch(() => {});
    return () => {
      gone = true;
    };
  }, [props.clientId]);
  return <div ref={box} style={{ display: 'flex', justifyContent: 'center', minHeight: 44 }} />;
}
