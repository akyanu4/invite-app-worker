import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import React, { useState } from 'react';
import { Image, KeyboardAvoidingView, Linking, Platform, Pressable, ScrollView, Switch, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { API_URL, adminSignIn, deleteMyAccount, googleSignIn, saveShopAd, signIn, signUp, uploadCard } from '../api';
import { GoogleButton } from '../GoogleButton';
import { Badge, Button, Chip, Field, Header } from '../components';
import { confirm, notify } from '../platform/notify';
import { setAdminToken, setShopToken } from '../storage';
import { C, F, s } from '../theme';
import type { AppConfig, ShopAd, ShopUser } from '../types';

export function AccountScreen(props: {
  shop: ShopUser | null;
  hasAdmin: boolean;
  config: AppConfig | null;
  onBack: () => void;
  onShop: (u: ShopUser | null) => void;
  onAdmin: () => void;
}) {
  const { shop, config } = props;
  const [mode, setMode] = useState<'in' | 'up'>('up');
  const [who, setWho] = useState<'customer' | 'shop'>('customer');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [shopName, setShopName] = useState('');
  const [city, setCity] = useState('');
  const [adminPw, setAdminPw] = useState('');
  const [adminCode, setAdminCode] = useState('');
  const [showAdmin, setShowAdmin] = useState(false);
  const [busy, setBusy] = useState('');
  const shopPrice = config ? `₹${config.prices.shop}` : 'a lower price';
  const customerPrice = config ? `₹${config.prices.customer}` : 'the normal price';
  const isCustomer = shop?.kind === 'customer';
  const freeUntil = config?.free_first?.until
    ? new Date(`${config.free_first.until}T12:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'long' })
    : '';
  const offerOpen = !!config?.free_first?.open;

  async function submit() {
    try {
      setBusy('shop');
      const r = mode === 'in'
        ? await signIn(phone, password)
        : await signUp(who === 'customer' ? { phone, password, name, kind: 'customer' } : { phone, password, name, shop_name: shopName, city });
      await setShopToken(r.token);
      props.onShop(r.user);
      setPassword('');
    } catch (e) {
      notify(mode === 'in' ? 'Couldn’t sign in' : 'Couldn’t register', e instanceof Error ? e.message : String(e));
    } finally {
      setBusy('');
    }
  }

  async function google(credential: string) {
    try {
      setBusy('shop');
      const r = await googleSignIn(credential);
      await setShopToken(r.token);
      props.onShop(r.user);
    } catch (e) {
      notify('Couldn’t sign in with Google', e instanceof Error ? e.message : String(e));
    } finally {
      setBusy('');
    }
  }

  async function admin() {
    try {
      setBusy('admin');
      const r = await adminSignIn(adminPw, adminCode);
      await setAdminToken(r.token);
      setAdminPw('');
      setAdminCode('');
      props.onAdmin();
    } catch (e) {
      notify('Couldn’t open admin', e instanceof Error ? e.message : String(e));
    } finally {
      setBusy('');
    }
  }

  return (
    <SafeAreaView style={s.screen}>
      <Header title="Account" onBack={props.onBack} />
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={[s.column, s.scroll]} keyboardShouldPersistTaps="handled">
          {shop && isCustomer ? (
            <View style={s.panel}>
              <Text style={s.section}>{shop.name}</Text>
              <Text style={s.small}>{shop.email || shop.phone}</Text>
              <Text style={[s.small, { marginTop: 12, color: C.ink }]}>
                {shop.free_available
                  ? `Your first video is free${freeUntil ? ` (offer till ${freeUntil})` : ''}. Pick a design while you are signed in and there is nothing to pay.`
                  : `Your free video is used. Each video costs ${customerPrice}.`}
              </Text>
              <Button
                title="Sign out"
                icon="log-out-outline"
                variant="secondary"
                style={{ marginTop: 14 }}
                onPress={async () => {
                  await setShopToken(null);
                  props.onShop(null);
                }}
              />
              <Pressable
                accessibilityRole="button"
                hitSlop={8}
                style={{ alignSelf: 'center', marginTop: 14 }}
                onPress={async () => {
                  if (!(await confirm('Delete my account?', 'This removes your details and all your videos. It cannot be undone.', 'Delete'))) return;
                  try {
                    await deleteMyAccount();
                    await setShopToken(null);
                    props.onShop(null);
                    notify('Deleted', 'Your account and videos were removed.');
                  } catch (e) {
                    notify('Could not delete', e instanceof Error ? e.message : String(e));
                  }
                }}
              >
                <Text style={{ fontFamily: F.medium, fontSize: 12, color: C.faint }}>Delete my account and videos</Text>
              </Pressable>
            </View>
          ) : null}
          {shop && !isCustomer ? (
            <View style={s.panel}>
              <View style={[s.row, { justifyContent: 'space-between' }]}>
                <View style={{ flex: 1 }}>
                  <Text style={s.section}>{shop.shop_name}</Text>
                  <Text style={s.small}>
                    {shop.name} · {shop.phone}
                    {shop.city ? ` · ${shop.city}` : ''}
                  </Text>
                </View>
                {shop.status === 'approved' ? (
                  <Badge label="Approved" tone="green" />
                ) : shop.status === 'pending' ? (
                  <Badge label="Waiting for approval" tone="gold" />
                ) : (
                  <Badge label="Not approved" tone="red" />
                )}
              </View>
              <Text style={[s.small, { marginTop: 12, color: C.ink }]}>
                {shop.status === 'approved'
                  ? `Each video costs ${shopPrice} while you are signed in.`
                  : shop.status === 'pending'
                    ? `We check new shops by phone. Until then videos cost ${customerPrice}; after approval they cost ${shopPrice}.`
                    : 'Your shop registration was not approved. Contact us if you think this is a mistake.'}
              </Text>
              <Button
                title="Sign out"
                icon="log-out-outline"
                variant="secondary"
                style={{ marginTop: 14 }}
                onPress={async () => {
                  await setShopToken(null);
                  props.onShop(null);
                }}
              />
            </View>
          ) : null}
          {shop ? (isCustomer ? null : <ShopAdForm shop={shop} onSaved={props.onShop} />) : (
            <>
              {who === 'customer' ? (
                <>
                  <Text style={s.display}>{offerOpen ? 'Sign up, first video free' : 'Sign up'}</Text>
                  <Text style={[s.muted, { marginTop: 6, marginBottom: 18 }]}>
                    {offerOpen
                      ? `Your first video is free${freeUntil ? ` (launch offer till ${freeUntil})` : ''}. After that each video costs ${customerPrice}. Continue with your Google account (one free video for each Gmail address), then make your invitation while you are signed in.`
                      : `Sign up to keep your videos together. Each video costs ${customerPrice}.`}
                  </Text>
                </>
              ) : (
                <>
                  <Text style={s.display}>For shops</Text>
                  <Text style={[s.muted, { marginTop: 6, marginBottom: 18 }]}>
                    Card printers and shops pay {shopPrice} per video instead of {customerPrice}. Register once; we approve your
                    shop, usually within a day.
                  </Text>
                </>
              )}
              <View style={[s.row, { marginBottom: 16 }]}>
                <Chip label={who === 'customer' ? 'Sign up' : 'Register a shop'} on={mode === 'up'} onPress={() => setMode('up')} />
                <Chip label="Sign in" on={mode === 'in'} onPress={() => setMode('in')} />
              </View>
              {who === 'customer' && config?.google_signin ? (
                <View style={{ marginBottom: 6 }}>
                  <GoogleButton onCredential={google} />
                </View>
              ) : null}
              {who === 'customer' && mode === 'up' ? (
                config?.google_signin ? null : (
                  <Text style={[s.small, { color: C.ink }]}>Sign-up is being set up. Please check again soon.</Text>
                )
              ) : (
              <>
              {who === 'customer' && mode === 'in' ? (
                <Text style={[s.small, { marginBottom: 8, textAlign: 'center' }]}>Registered earlier with a mobile number? Sign in here.</Text>
              ) : null}
              <View style={[s.panel, { paddingBottom: 4 }]}>
                {mode === 'up' && (
                  <>
                    <Field label="Your name" value={name} onChange={setName} hint="Ayaan Khan" />
                    {who === 'shop' && (
                      <>
                        <Field label="Shop name" value={shopName} onChange={setShopName} hint="Noor Card Printers" />
                        <Field label="City" value={city} onChange={setCity} hint="Hyderabad" />
                      </>
                    )}
                  </>
                )}
                <Field label="Mobile number" value={phone} onChange={setPhone} hint="98765 43210" keyboard="phone-pad" autoCap="none" />
                <Field
                  label="Password"
                  value={password}
                  onChange={setPassword}
                  secure
                  autoCap="none"
                  note={mode === 'up' ? 'At least 6 characters.' : undefined}
                />
              </View>
              <Button
                title={mode === 'in' ? 'Sign in' : who === 'customer' ? 'Sign up' : 'Register shop'}
                onPress={submit}
                busy={busy === 'shop'}
                disabled={!phone || !password || (mode === 'up' && (!name || (who === 'shop' && !shopName)))}
                style={{ marginTop: 14 }}
              />
              </>
              )}
              <Pressable
                accessibilityRole="button"
                onPress={() => setWho(who === 'customer' ? 'shop' : 'customer')}
                style={{ alignSelf: 'center', marginTop: 18 }}
                hitSlop={8}
              >
                <Text style={{ fontFamily: F.medium, fontSize: 14, color: C.maroon }}>
                  {who === 'customer' ? 'Card printer or videographer? Register your shop' : 'Back to customer sign-up'}
                </Text>
              </Pressable>
            </>
          )}

          <View style={{ marginTop: 36 }}>
            {props.hasAdmin ? (
              <Button title="Open admin" icon="shield-checkmark-outline" variant="secondary" onPress={props.onAdmin} />
            ) : showAdmin ? (
              <View style={[s.panel, { paddingBottom: 4 }]}>
                <Field label="Admin password" value={adminPw} onChange={setAdminPw} secure autoCap="none" />
                {props.config?.admin_2fa ? (
                  <Field label="6-digit code from your authenticator app" value={adminCode} onChange={setAdminCode} keyboard="number-pad" autoCap="none" />
                ) : null}
                <Button title="Open admin" onPress={admin} busy={busy === 'admin'} disabled={!adminPw} style={{ marginBottom: 12 }} />
              </View>
            ) : (
              <Pressable accessibilityRole="button" onPress={() => setShowAdmin(true)} style={[s.row, { alignSelf: 'center' }]} hitSlop={8}>
                <Ionicons name="shield-outline" size={15} color={C.faint} />
                <Text style={{ fontFamily: F.medium, fontSize: 13, color: C.faint, marginLeft: 5 }}>Admin</Text>
              </Pressable>
            )}
          </View>
          <Text style={{ fontFamily: F.body, fontSize: 12, color: C.faint, textAlign: 'center', marginTop: 14, paddingHorizontal: 12 }}>
            Quick Invitations uses AI to help create your invitation video. Please check names, dates and venue before you share.
          </Text>
          <View style={[s.row, { justifyContent: 'center', gap: 18, marginTop: 14 }]}>
            <Pressable onPress={() => Linking.openURL(`${API_URL || ''}/privacy.html`)} hitSlop={8}>
              <Text style={{ fontFamily: F.medium, fontSize: 12, color: C.faint }}>Privacy</Text>
            </Pressable>
            <Pressable onPress={() => Linking.openURL(`${API_URL || ''}/terms.html`)} hitSlop={8}>
              <Text style={{ fontFamily: F.medium, fontSize: 12, color: C.faint }}>Terms</Text>
            </Pressable>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

/** The shop's own card at the end of every video it makes: name, a line about it, phone, address and logo. */
function ShopAdForm(props: { shop: ShopUser; onSaved: (u: ShopUser) => void }) {
  const { shop } = props;
  const saved: ShopAd = shop.ad ?? { enabled: false, name: shop.shop_name, phone: shop.phone, address: shop.city ?? '' };
  const [ad, setAd] = useState<ShopAd>(saved);
  const [logo, setLogo] = useState<{ uri: string; mimeType?: string | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof ShopAd) => (v: string) => setAd((a) => ({ ...a, [k]: v }));

  async function pickLogo() {
    if (Platform.OS !== 'web') {
      const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!perm.granted) return notify('Permission needed', 'Allow photo access to choose your logo.');
    }
    // quality 1 keeps the file as it is: any lower value turns a transparent PNG into a JPEG with a white box
    const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 1 });
    if (!res.canceled && res.assets?.[0]) setLogo({ uri: res.assets[0].uri, mimeType: res.assets[0].mimeType });
  }

  async function save() {
    try {
      setBusy(true);
      const logo_url = logo ? await uploadCard(logo.uri, logo.mimeType, 'logo') : ad.logo_url;
      const user = await saveShopAd({ ...ad, logo_url });
      props.onSaved(user);
      setAd(user.ad ?? ad);
      setLogo(null);
      notify('Saved', ad.enabled ? 'Your shop’s card will be shown at the end of every video you make.' : 'Your shop’s card is turned off.');
    } catch (e) {
      notify('Couldn’t save', e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const logoUri = logo?.uri ?? ad.logo_url;
  return (
    <View style={{ marginTop: 22 }}>
      <Text style={s.section}>Your shop at the end of videos</Text>
      <Text style={[s.small, { marginTop: 4, marginBottom: 12 }]}>
        Every video you make ends with a short card: “Video invitation by” your shop, with your phone and address, so
        guests know who to call.
      </Text>
      <View style={[s.panel, { paddingBottom: 6 }]}>
        <View style={[s.row, { justifyContent: 'space-between', marginBottom: 12 }]}>
          <Text style={[s.body, { fontFamily: F.semi, flex: 1 }]}>Show my shop’s card</Text>
          <Switch
            value={ad.enabled}
            onValueChange={(v) => setAd((a) => ({ ...a, enabled: v }))}
            trackColor={{ true: C.maroon, false: C.line }}
            accessibilityLabel="Show my shop’s card at the end of videos"
          />
        </View>
        <Field label="Name shown" value={ad.name} onChange={set('name')} hint="Noor Video & Photo Studio" />
        <Field label="A line about you (optional)" value={ad.tagline ?? ''} onChange={set('tagline')} hint="Wedding films and photography" />
        <Field label="Phone / WhatsApp" value={ad.phone ?? ''} onChange={set('phone')} hint="98765 43210" keyboard="phone-pad" />
        <Field label="Address (optional)" value={ad.address ?? ''} onChange={set('address')} hint="Main Road, Mehdipatnam, Hyderabad" />
        <View style={[s.row, { marginBottom: 12 }]}>
          {logoUri ? (
            <Image source={{ uri: logoUri }} style={{ width: 56, height: 56, borderRadius: 10, marginRight: 12 }} resizeMode="contain" />
          ) : (
            <View style={{ width: 56, height: 56, borderRadius: 10, marginRight: 12, backgroundColor: C.goldSoft,
                           alignItems: 'center', justifyContent: 'center' }}>
              <Ionicons name="image-outline" size={22} color={C.gold} />
            </View>
          )}
          <Button title={logoUri ? 'Change logo' : 'Add logo (optional)'} icon="image-outline" variant="secondary" onPress={pickLogo} style={{ flex: 1 }} />
        </View>
      </View>
      <Button title="Save" onPress={save} busy={busy} disabled={ad.enabled && !ad.name.trim()} style={{ marginTop: 14 }} />
    </View>
  );
}
