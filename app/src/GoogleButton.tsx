import React from 'react';
import { Text } from 'react-native';
import { C, s } from './theme';

/** The phone app has no Google button yet: customers sign up on the website. */
export function GoogleButton(_props: { clientId: string; onCredential: (idToken: string) => void }) {
  return <Text style={[s.small, { color: C.ink }]}>Open quickinvitations.vercel.app in your browser to continue with Google.</Text>;
}
