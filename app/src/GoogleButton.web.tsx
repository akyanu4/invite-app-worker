import React, { useState } from 'react';
import { Pressable, Text } from 'react-native';
import { notify } from './platform/notify';
import { C, F } from './theme';

// Firebase project that holds Google sign-in (the same one Noor-ul-Hasrat and Dargah Hub use); the web key is public by design.
const FIREBASE = {
  apiKey: 'AIzaSyC2DoJUQfk2NAOvBuD8ION65l7JyHfMU1g',
  authDomain: 'siddiqgulshan-25903.firebaseapp.com',
  projectId: 'siddiqgulshan-25903',
};
const V = '10.12.2';
// a real runtime import from Google's CDN: the app's bundler must not try to include it
const load = new Function('u', 'return import(u)') as (u: string) => Promise<any>;

/** "Continue with Google": opens Google's sign-in window and hands back the Firebase ID token. */
export function GoogleButton(props: { onCredential: (idToken: string) => void }) {
  const [busy, setBusy] = useState(false);
  async function go() {
    try {
      setBusy(true);
      const base = `https://www.gstatic.com/firebasejs/${V}/`;
      const [app, auth] = await Promise.all([load(base + 'firebase-app.js'), load(base + 'firebase-auth.js')]);
      const a = app.getApps().length ? app.getApp('qi') ?? app.getApp() : app.initializeApp(FIREBASE, 'qi');
      const r = await auth.signInWithPopup(auth.getAuth(a), new auth.GoogleAuthProvider());
      props.onCredential(await r.user.getIdToken());
    } catch (e: any) {
      if (e?.code !== 'auth/popup-closed-by-user' && e?.code !== 'auth/cancelled-popup-request')
        notify('Couldn’t sign in with Google', e?.code === 'auth/unauthorized-domain' ? 'This website is not allowed for Google sign-in yet.' : 'Try again.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <Pressable
      accessibilityRole="button"
      onPress={go}
      disabled={busy}
      style={{
        alignSelf: 'center',
        flexDirection: 'row',
        alignItems: 'center',
        justifyContent: 'center',
        minWidth: 280,
        height: 48,
        borderRadius: 24,
        borderWidth: 1,
        borderColor: '#DADCE0',
        backgroundColor: '#FFFFFF',
        paddingHorizontal: 20,
        opacity: busy ? 0.6 : 1,
      }}
    >
      <Text style={{ fontSize: 20, fontWeight: '700', color: '#4285F4', marginRight: 10 }}>G</Text>
      <Text style={{ fontFamily: F.semi, fontSize: 15, color: C.ink }}>{busy ? 'Opening Google...' : 'Continue with Google'}</Text>
    </Pressable>
  );
}
