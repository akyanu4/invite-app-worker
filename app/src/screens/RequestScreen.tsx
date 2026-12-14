import { Ionicons } from '@expo/vector-icons';
import React, { useState } from 'react';
import { ScrollView, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { sendRequest } from '../api';
import { Button, Chip, Field, Header } from '../components';
import { C, F, s } from '../theme';
import type { ShopUser } from '../types';

const KINDS = ['Wedding', 'Nikah', 'Engagement', 'Birthday', 'Baby shower', 'Anniversary', 'Housewarming', 'Business or event', 'Other'];
const LANGUAGES = ['English', 'Urdu', 'Hindi', 'Telugu', 'Punjabi', 'Other'];
const CONTACT = ['WhatsApp', 'Call', 'Email'];

/** "Want something special?": a contact form to ask us to make a custom invitation. */
export function RequestScreen(props: { shop: ShopUser | null; onBack: () => void }) {
  const [kind, setKind] = useState('');
  const [name, setName] = useState(props.shop?.name ?? '');
  const [phone, setPhone] = useState(props.shop?.phone ?? '');
  const [email, setEmail] = useState(props.shop?.email ?? '');
  const [pref, setPref] = useState('WhatsApp');
  const [date, setDate] = useState('');
  const [city, setCity] = useState(props.shop?.city ?? '');
  const [language, setLanguage] = useState('English');
  const [budget, setBudget] = useState('');
  const [details, setDetails] = useState('');
  const [trap, setTrap] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [sent, setSent] = useState(false);

  const submit = async () => {
    setError('');
    setBusy(true);
    try {
      await sendRequest({ kind, name, phone, email, contact_pref: pref, event_date: date, city, language, budget, details, website: trap });
      setSent(true);
    } catch (e) {
      setError(String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  };

  if (sent) {
    return (
      <SafeAreaView style={s.screen} edges={['top', 'left', 'right']}>
        <Header title="Special invitation" onBack={props.onBack} />
        <ScrollView contentContainerStyle={[s.column, s.scroll, { alignItems: 'center', paddingTop: 40 }]}>
          <Ionicons name="checkmark-circle" size={64} color={C.gold} />
          <Text style={{ fontFamily: F.display, fontSize: 24, color: C.maroon, marginTop: 14, textAlign: 'center' }}>Request received</Text>
          <Text style={[s.body, { textAlign: 'center', marginTop: 10 }]}>
            Thank you, {name.split(' ')[0]}. We will contact you on {pref === 'Email' && email ? email : phone || email} to talk about your {kind.toLowerCase()} invitation.
          </Text>
          <View style={{ height: 24 }} />
          <Button title="Back to designs" onPress={props.onBack} />
        </ScrollView>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={s.screen} edges={['top', 'left', 'right']}>
      <Header title="Special invitation" onBack={props.onBack} />
      <ScrollView contentContainerStyle={[s.column, s.scroll]} keyboardShouldPersistTaps="handled">
        <Text style={[s.body, { marginBottom: 16 }]}>
          Want something made just for you? Tell us what you need and we will get back to you with ideas and a price.
        </Text>

        <Text style={s.label}>Type of invitation</Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', marginBottom: 14 }}>
          {KINDS.map((k) => (
            <View key={k} style={{ marginRight: 8, marginBottom: 8 }}>
              <Chip label={k} on={kind === k} onPress={() => setKind(k)} />
            </View>
          ))}
        </View>

        <Field label="Your name" value={name} onChange={setName} hint="Full name" />
        <Field label="Mobile / WhatsApp number" value={phone} onChange={setPhone} keyboard="phone-pad" hint="With country code if outside India" />
        <Field label="Email (optional)" value={email} onChange={setEmail} autoCap="none" hint="you@gmail.com" />

        <Text style={s.label}>How should we reach you?</Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', marginBottom: 14 }}>
          {CONTACT.map((k) => (
            <View key={k} style={{ marginRight: 8, marginBottom: 8 }}>
              <Chip label={k} on={pref === k} onPress={() => setPref(k)} />
            </View>
          ))}
        </View>

        <Field label="Event date (if you know it)" value={date} onChange={setDate} hint="e.g. 20 February 2027" />
        <Field label="City" value={city} onChange={setCity} />

        <Text style={s.label}>Language of the invitation</Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', marginBottom: 14 }}>
          {LANGUAGES.map((k) => (
            <View key={k} style={{ marginRight: 8, marginBottom: 8 }}>
              <Chip label={k} on={language === k} onPress={() => setLanguage(k)} />
            </View>
          ))}
        </View>

        <Text style={s.label}>What should we make?</Text>
        <TextInput
          multiline
          style={[s.input, { minHeight: 130, paddingTop: 10, textAlignVertical: 'top' }]}
          value={details}
          onChangeText={setDetails}
          placeholder="Names, venue, the story or theme you imagine, colours, music, photos you will send, anything special."
          placeholderTextColor={C.faint}
          maxLength={2000}
        />
        <Text style={[s.small, { marginTop: 4, marginBottom: 14 }]}>You can send photos and a printed card on WhatsApp after we reply.</Text>

        <Field label="Budget (optional)" value={budget} onChange={setBudget} hint="e.g. up to 2000 rupees" />

        {/* hidden from people; robots fill it in and are ignored */}
        <TextInput
          value={trap}
          onChangeText={setTrap}
          accessibilityElementsHidden
          importantForAccessibility="no"
          tabIndex={-1}
          autoComplete="off"
          style={{ position: 'absolute', left: -9999, width: 1, height: 1, opacity: 0 }}
        />

        {!!error && <Text style={{ fontFamily: F.body, fontSize: 14, color: C.danger, marginBottom: 12 }}>{error}</Text>}
        <Button title="Send request" icon="paper-plane-outline" onPress={submit} busy={busy} />
        <Text style={[s.small, { marginTop: 10, textAlign: 'center' }]}>We only use your details to reply to this request.</Text>
      </ScrollView>
    </SafeAreaView>
  );
}
