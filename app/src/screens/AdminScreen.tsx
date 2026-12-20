import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Image, Linking, Platform, Pressable, RefreshControl, ScrollView, Text, View } from 'react-native';
import * as DocumentPicker from 'expo-document-picker';
import * as ImagePicker from 'expo-image-picker';
import { SafeAreaView } from 'react-native-safe-area-context';
import { adminOrder, adminPayment, adminRequests, adminRequestStatus, adminPromoActive, adminSavePromo, adminShop, adminShopCard, adminDeleteShop, uploadCard, uploadSong, getCatalog, adminFunnel, adminSetup, adminSummary, adminTestAlert, type Funnel, type SetupItem, type AdminSummary } from '../api';
import { Badge, Button, Chip, Field, Header, IconButton } from '../components';
import { confirm, notify } from '../platform/notify';
import { setAdminToken } from '../storage';
import { C, F, s } from '../theme';
import type { Catalog, CustomRequest, Order } from '../types';

type Tab = 'held' | 'payments' | 'shops' | 'promos' | 'orders' | 'requests' | 'setup' | 'numbers';

const when = (d?: string | null) =>
  d ? new Date(d).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : '';

function Row(props: { children: React.ReactNode; first?: boolean }) {
  return <View style={{ paddingVertical: 12, borderTopWidth: props.first ? 0 : 1, borderTopColor: C.line }}>{props.children}</View>;
}

function payTone(o: Order) {
  return o.pay_status === 'paid' ? 'green' : o.pay_status === 'submitted' ? 'gold' : o.pay_status === 'rejected' ? 'red' : 'grey';
}

export function AdminScreen(props: { onBack: () => void; onSignedOut: () => void }) {
  const [data, setData] = useState<AdminSummary | null>(null);
  const [tab, setTab] = useState<Tab>('held');
  const [setup, setSetup] = useState<SetupItem[] | null>(null);
  const [funnel, setFunnel] = useState<Funnel | null>(null);
  const [reqs, setReqs] = useState<CustomRequest[] | null>(null);
  useEffect(() => {
    if (tab === 'requests') adminRequests().then(setReqs).catch(() => {});
    if (tab === 'setup') adminSetup().then((r) => setSetup(r.items)).catch(() => {});
    if (tab === 'numbers') adminFunnel().then(setFunnel).catch(() => {});
  }, [tab]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState('');
  const [code, setCode] = useState('');
  const [pct, setPct] = useState('100');
  const [maxUses, setMaxUses] = useState('');
  const [expires, setExpires] = useState('');
  const [note, setNote] = useState('');
  const [remakeFor, setRemakeFor] = useState<string | null>(null);
  const [cardFor, setCardFor] = useState<string | null>(null);
  const [card, setCard] = useState({ name: '', tagline: '', phone: '', address: '', logo_url: '', enabled: true });
  const [newLogo, setNewLogo] = useState<{ uri: string; mimeType?: string | null } | null>(null);
  const [remakeNote, setRemakeNote] = useState('');
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  // another design or song for the same details: left alone, the order keeps its own
  const [pickDesign, setPickDesign] = useState<string | null>(null);
  const [pickSong, setPickSong] = useState<string | null>(null);
  const [reread, setReread] = useState(false);
  const [ownSong, setOwnSong] = useState<{ uri: string; name: string; mimeType?: string | null } | null>(null);
  // details corrected by hand before making again (the card photo is then not read again)
  const [edit, setEdit] = useState<{ fields: Record<string, string>; events: Record<string, string>[] } | null>(null);
  const SECOND = ['c2_bride_name', 'c2_bride_short', 'c2_bride_father', 'c2_bride_relation', 'c2_groom_name', 'c2_groom_short', 'c2_groom_father', 'c2_groom_relation'];
  const openEdit = (o: { extracted?: { fields?: any; events?: any[] } | null }) => {
    const f: Record<string, string> = {};
    for (const [k, v] of Object.entries(o.extracted?.fields ?? {})) f[k] = String(v ?? '');
    for (const k of SECOND) if (!(k in f)) f[k] = '';
    setEdit({ fields: f, events: (o.extracted?.events ?? []).map((e: any) => Object.fromEntries(Object.entries(e).map(([k, v]) => [k, String(v ?? '')]))) });
  };
  const startRemake = (id: string) => {
    setRemakeFor(id);
    setEdit(null);
    setPickDesign(null);
    setPickSong(null);
    setReread(false);
    setOwnSong(null);
    if (!catalog) getCatalog().then(setCatalog).catch(() => null);
    setRemakeNote('We made your invitation video even better. Please use this new version. Apologies for any trouble.');
  };
  const remakeBox = (o: { id: string; category?: string; template?: string; extracted?: { fields?: any; events?: any[] } | null }) =>
    remakeFor === o.id ? (
      <View style={{ marginTop: 12 }}>
        <Field
          label="Message to the customer"
          value={remakeNote}
          onChange={setRemakeNote}
          autoCap="sentences"
          note="Emailed with the new video when it is ready, if the customer signed in with Google. Clear it to send the usual ready email."
        />
        {catalog && (
          <View style={{ marginTop: 6 }}>
            <Text style={[s.small, { fontFamily: F.semi, marginBottom: 4 }]}>Design (now: {pickDesign ?? o.template})</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false}>
              {catalog.templates
                .filter((t) => (t.category ?? 'marriage') === (o.category ?? 'marriage'))
                .map((t) => (
                  <View key={t.id} style={{ marginRight: 6 }}>
                    <Chip label={t.code ? `${t.code} ${t.id}` : t.id} on={(pickDesign ?? o.template) === t.id} onPress={() => setPickDesign(t.id === o.template ? null : t.id)} />
                  </View>
                ))}
            </ScrollView>
            <Text style={[s.small, { fontFamily: F.semi, marginTop: 8, marginBottom: 4 }]}>Song {pickSong === null ? '(unchanged)' : ''}</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false}>
              <View style={{ marginRight: 6 }}>
                <Chip label="Keep as it is" on={pickSong === null && !ownSong} onPress={() => { setPickSong(null); setOwnSong(null); }} />
              </View>
              <View style={{ marginRight: 6 }}>
                <Chip label="Design's own" on={pickSong === ''} onPress={() => { setPickSong(''); setOwnSong(null); }} />
              </View>
              <View style={{ marginRight: 6 }}>
                <Chip
                  label={ownSong ? `Own song: ${ownSong.name.slice(0, 24)}` : 'Choose our own song…'}
                  icon="musical-notes-outline"
                  on={!!ownSong}
                  onPress={async () => {
                    const r = await DocumentPicker.getDocumentAsync({ type: 'audio/*', copyToCacheDirectory: true, multiple: false });
                    if (!r.canceled && r.assets?.[0]) {
                      setOwnSong({ uri: r.assets[0].uri, name: r.assets[0].name, mimeType: r.assets[0].mimeType });
                      setPickSong(null);
                    }
                  }}
                />
              </View>
              {catalog.music.map((m) => (
                <View key={m.id} style={{ marginRight: 6 }}>
                  <Chip label={m.title} on={pickSong === m.id} onPress={() => { setPickSong(m.id); setOwnSong(null); }} />
                </View>
              ))}
            </ScrollView>
          </View>
        )}
        {o.extracted?.fields && !edit ? (
          <Pressable hitSlop={6} style={{ marginTop: 6 }} onPress={() => setReread(!reread)}>
            <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon }}>
              {reread ? '☑ Read the card photo again' : '☐ Read the card photo again (otherwise the details read before are reused)'}
            </Text>
          </Pressable>
        ) : null}
        {o.extracted?.fields ? (
          <Pressable hitSlop={6} style={{ marginTop: 6, marginBottom: 4 }} onPress={() => (edit ? setEdit(null) : openEdit(o))}>
            <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon }}>{edit ? 'Use the details as read' : 'Correct the details first (names, parents, dates)'}</Text>
          </Pressable>
        ) : null}
        {edit && (
          <View style={{ marginTop: 6 }}>
            <Text style={s.small}>The card photo is not read again; these details are used as they are. Keys starting c2_ are the second couple.</Text>
            {Object.keys(edit.fields).map((k) => (
              <Field key={k} label={k} value={edit.fields[k]} autoCap="none" onChange={(v) => setEdit((e) => (e ? { ...e, fields: { ...e.fields, [k]: v } } : e))} />
            ))}
            {edit.events.map((ev, i) => (
              <View key={i} style={{ marginTop: 8 }}>
                <Text style={[s.small, { fontFamily: F.semi }]}>Event {i + 1}</Text>
                {Object.keys(ev).map((k) => (
                  <Field key={k} label={k} value={ev[k]} autoCap="none" onChange={(v) => setEdit((e) => (e ? { ...e, events: e.events.map((x, j) => (j === i ? { ...x, [k]: v } : x)) } : e))} />
                ))}
              </View>
            ))}
          </View>
        )}
        <View style={[s.row, { marginTop: 8, gap: 10 }]}>
          <Button
            title="Make again"
            icon="refresh"
            busy={busy === `re-${o.id}`}
            disabled={!!busy}
            style={{ flex: 1, height: 44 }}
            onPress={() => {
              const n = remakeNote;
              const ed = edit;
              setRemakeFor(null);
              setEdit(null);
              const pd = pickDesign;
              const ps = pickSong;
              const own = ownSong;
              act(`re-${o.id}`, async () => adminOrder(o.id, 'remake', n, { ...(ed ?? {}), ...(reread ? { reread: true } : {}), ...(pd ? { template: pd } : {}), ...(own ? { music_url: await uploadSong(own.uri, own.name, own.mimeType) } : ps !== null ? { music_id: ps } : {}) }));
            }}
          />
          <Button title="Cancel" variant="secondary" style={{ flex: 1, height: 44 }} onPress={() => setRemakeFor(null)} />
        </View>
      </View>
    ) : null;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await adminSummary());
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      if (/sign-in|401/i.test(msg)) {
        await setAdminToken(null);
        props.onSignedOut();
        return;
      }
      notify('Couldn’t load', msg);
    } finally {
      setLoading(false);
    }
  }, [props]);

  useEffect(() => {
    load();
  }, [load]);

  async function act(key: string, fn: () => Promise<unknown>) {
    try {
      setBusy(key);
      await fn();
      await load();
    } catch (e) {
      notify('Not saved', e instanceof Error ? e.message : String(e));
    } finally {
      setBusy('');
    }
  }

  const pendingShops = data?.shops.filter((u) => u.status === 'pending').length ?? 0;
  const held = data?.held ?? [];

  return (
    <SafeAreaView style={s.screen}>
      <Header
        title="Admin"
        onBack={props.onBack}
        right={
          <IconButton
            icon="log-out-outline"
            label="Sign out of admin"
            onPress={async () => {
              await setAdminToken(null);
              props.onSignedOut();
            }}
          />
        }
      />
      <View style={[s.column, { paddingHorizontal: 20 }]}>
        <Text style={[s.small, { marginBottom: 8, color: data && (data.worker_silent_minutes == null || data.worker_silent_minutes > 40) ? C.maroon : C.muted }]}>
          {!data ? '' : data.worker_silent_minutes == null ? 'Video PC: has not reported yet' : data.worker_silent_minutes > 40 ? `Video PC silent for ${data.worker_silent_minutes} minutes: check that it is on` : `Video PC reported ${data.worker_silent_minutes} min ago`}
        </Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', rowGap: 8, paddingBottom: 12 }}>
          <Chip label={`Held videos${held.length ? ` (${held.length})` : ''}`} on={tab === 'held'} onPress={() => setTab('held')} />
          <Chip label={`Payments${data?.payments.length ? ` (${data.payments.length})` : ''}`} on={tab === 'payments'} onPress={() => setTab('payments')} />
          <Chip label={`Shops${pendingShops ? ` (${pendingShops})` : ''}`} on={tab === 'shops'} onPress={() => setTab('shops')} />
          <Chip label={`Requests${data?.requests_new ? ` (${data.requests_new})` : ''}`} on={tab === 'requests'} onPress={() => setTab('requests')} />
          <Chip label="Promo codes" on={tab === 'promos'} onPress={() => setTab('promos')} />
          <Chip label="Recent videos" on={tab === 'orders'} onPress={() => setTab('orders')} />
          <Chip label="Numbers" on={tab === 'numbers'} onPress={() => setTab('numbers')} />
          <Chip label="Setup" on={tab === 'setup'} onPress={() => setTab('setup')} />
        </View>
      </View>
      <ScrollView
        contentContainerStyle={[s.column, s.scroll, { paddingTop: 0 }]}
        refreshControl={<RefreshControl refreshing={loading} onRefresh={load} />}
        keyboardShouldPersistTaps="handled"
      >
        {!data ? (
          <ActivityIndicator color={C.maroon} style={{ marginTop: 40 }} />
        ) : tab === 'held' ? (
          <>
            <Text style={[s.small, { marginBottom: 10 }]}>
              The quality check found something it could not fix in these videos. Watch each one: release it to the
              customer if it looks right, or make it again (for example after a fix on the PC).
            </Text>
            <Pressable
              hitSlop={6}
              onPress={async () => {
                try {
                  const r = await adminTestAlert();
                  notify(r.email === 'sent' ? 'Test email sent' : 'Email did not go', r.email === 'sent' ? `Sent to ${r.to}. Check the inbox and spam.` : r.email);
                } catch (e: any) {
                  notify('Test failed', String(e?.message || e));
                }
              }}
              style={{ marginBottom: 10 }}
            >
              <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon }}>Send a test alert email</Text>
            </Pressable>
            <View style={[s.panel, { paddingVertical: 0 }]}>
              {held.length === 0 && <Text style={[s.muted, { paddingVertical: 16 }]}>No videos waiting for a look.</Text>}
              {held.map((o, i) => (
                <Row key={o.id} first={i === 0}>
                  <View style={[s.row, { justifyContent: 'space-between' }]}>
                    <Text style={[s.body, { fontFamily: F.semi }]}>
                      {o.category} · {o.template}
                    </Text>
                    <Text style={s.small}>{when(o.created_at)}</Text>
                  </View>
                  {!!o.error && <Text style={[s.body, { marginTop: 4, color: C.maroon }]}>{o.error}</Text>}
                  <View style={[s.row, { marginTop: 4, gap: 16 }]}>
                    {!!o.preview_url && (
                      <Pressable onPress={() => Linking.openURL(o.preview_url!)} hitSlop={6}>
                        <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon }}>Watch preview</Text>
                      </Pressable>
                    )}
                    {!!o.final_url && (
                      <Pressable onPress={() => Linking.openURL(o.final_url!)} hitSlop={6}>
                        <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon }}>Watch full video</Text>
                      </Pressable>
                    )}
                  </View>
                  <View style={[s.row, { marginTop: 10, gap: 10 }]}>
                    <Button
                      title="Release"
                      icon="checkmark"
                      busy={busy === `rel-${o.id}`}
                      disabled={!!busy}
                      onPress={() => act(`rel-${o.id}`, () => adminOrder(o.id, 'release'))}
                      style={{ flex: 1, height: 44 }}
                    />
                    <Button
                      title="Make again"
                      icon="refresh"
                      variant="secondary"
                      disabled={!!busy}
                      style={{ flex: 1, height: 44 }}
                      busy={busy === `re-${o.id}`}
                      onPress={() => startRemake(o.id)}
                    />
                  </View>
                  {remakeBox(o)}
                </Row>
              ))}
            </View>
          </>
        ) : tab === 'payments' ? (
          <>
            <Text style={[s.small, { marginBottom: 10 }]}>
              Check each transaction ID in your bank or UPI app, then approve it. Approving unlocks the video for the customer.
            </Text>
            <View style={[s.panel, { paddingVertical: 0 }]}>
              {data.payments.length === 0 && <Text style={[s.muted, { paddingVertical: 16 }]}>No payments waiting.</Text>}
              {data.payments.map((o, i) => (
                <Row key={o.id} first={i === 0}>
                  <View style={[s.row, { justifyContent: 'space-between' }]}>
                    <Text style={{ fontFamily: F.display, fontSize: 22, color: C.maroon }}>₹{o.price}</Text>
                    <Text style={s.small}>{when(o.created_at)}</Text>
                  </View>
                  <Text style={[s.body, { marginTop: 2 }]} selectable>
                    UTR <Text style={{ fontFamily: F.bold }}>{o.utr}</Text>
                  </Text>
                  <Text style={s.small}>
                    {o.category} · {o.template} · {o.id.slice(-8)}
                    {o.user_id ? ' · shop' : ''}
                  </Text>
                  {!!o.preview_url && (
                    <Pressable onPress={() => Linking.openURL(o.preview_url!)} hitSlop={6}>
                      <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon, marginTop: 4 }}>Watch preview</Text>
                    </Pressable>
                  )}
                  <View style={[s.row, { marginTop: 10 }]}>
                    <Button
                      title="Approve"
                      icon="checkmark"
                      busy={busy === `ok-${o.id}`}
                      disabled={!!busy}
                      onPress={() => act(`ok-${o.id}`, () => adminPayment(o.id, true))}
                      style={{ flex: 1, marginRight: 10, height: 44 }}
                    />
                    <Button
                      title="Not received"
                      variant="secondary"
                      busy={busy === `no-${o.id}`}
                      disabled={!!busy}
                      onPress={async () => {
                        if (await confirm('Mark as not received?', 'The customer is asked to check the transaction ID and try again.', 'Mark not received'))
                          act(`no-${o.id}`, () => adminPayment(o.id, false));
                      }}
                      style={{ flex: 1, height: 44 }}
                    />
                  </View>
                </Row>
              ))}
            </View>
          </>
        ) : tab === 'shops' ? (
          <View style={[s.panel, { paddingVertical: 0 }]}>
            {data.shops.length === 0 && <Text style={[s.muted, { paddingVertical: 16 }]}>No shops have registered yet.</Text>}
            {data.shops.map((u, i) => (
              <Row key={u.id} first={i === 0}>
                <View style={[s.row, { justifyContent: 'space-between' }]}>
                  <Text style={[s.body, { fontFamily: F.semi, flex: 1 }]}>{u.shop_name}</Text>
                  <Badge label={u.status === 'pending' ? 'Pending' : u.status === 'approved' ? 'Approved' : 'Rejected'} tone={u.status === 'pending' ? 'gold' : u.status === 'approved' ? 'green' : 'red'} />
                </View>
                <Text style={s.small} selectable>
                  {u.name} · {u.phone}
                  {u.city ? ` · ${u.city}` : ''}
                </Text>
                {u.kind !== 'customer' && (
                  <Pressable
                    hitSlop={6}
                    style={{ marginTop: 8 }}
                    onPress={() => {
                      setCardFor(cardFor === u.id ? null : u.id);
                      setNewLogo(null);
                      setCard({ name: u.ad?.name ?? '', tagline: u.ad?.tagline ?? '', phone: u.ad?.phone ?? '', address: u.ad?.address ?? '', logo_url: u.ad?.logo_url ?? '', enabled: u.ad?.enabled ?? true });
                    }}
                  >
                    <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon }}>
                      {cardFor === u.id ? 'Close shop card' : 'Edit shop card (end of videos)'}
                    </Text>
                  </Pressable>
                )}
                {cardFor === u.id && (
                  <View style={{ marginTop: 10 }}>
                    <Field label="Name shown" value={card.name} onChange={(v) => setCard((c) => ({ ...c, name: v }))} />
                    <Field label="A line about the shop" value={card.tagline} onChange={(v) => setCard((c) => ({ ...c, tagline: v }))} autoCap="sentences" note="Up to 160 characters; long lines wrap onto more lines." />
                    <Field label="Phone / WhatsApp" value={card.phone} onChange={(v) => setCard((c) => ({ ...c, phone: v }))} keyboard="phone-pad" />
                    <Field label="Address" value={card.address} onChange={(v) => setCard((c) => ({ ...c, address: v }))} autoCap="sentences" />
                    <View style={[s.row, { marginBottom: 12 }]}>
                      {(newLogo?.uri || card.logo_url) ? (
                        <Image source={{ uri: newLogo?.uri || card.logo_url }} style={{ width: 56, height: 56, borderRadius: 10, marginRight: 12, backgroundColor: C.surface }} resizeMode="contain" />
                      ) : null}
                      <Button
                        title={newLogo || card.logo_url ? 'Change logo' : 'Add logo'}
                        icon="image-outline"
                        variant="secondary"
                        style={{ flex: 1, height: 44 }}
                        onPress={async () => {
                          if (Platform.OS !== 'web') {
                            const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
                            if (!perm.granted) return notify('Permission needed', 'Allow photo access to choose the logo.');
                          }
                          // quality 1 keeps a transparent PNG as it is
                          const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 1 });
                          if (!res.canceled && res.assets?.[0]) setNewLogo({ uri: res.assets[0].uri, mimeType: res.assets[0].mimeType });
                        }}
                      />
                    </View>
                    <Pressable hitSlop={6} style={{ marginBottom: 12 }} onPress={() => setCard((c) => ({ ...c, enabled: !c.enabled }))}>
                      <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon }}>
                        {card.enabled ? '☑ Show this card at the end of videos' : '☐ Show this card at the end of videos'}
                      </Text>
                    </Pressable>
                    <View style={[s.row, { gap: 10 }]}>
                      <Button
                        title="Save shop card"
                        busy={busy === `c-${u.id}`}
                        disabled={!!busy}
                        style={{ flex: 1, height: 44 }}
                        onPress={() => {
                          const id = u.id;
                          act(`c-${id}`, async () => {
                            const logo_url = newLogo ? await uploadCard(newLogo.uri, newLogo.mimeType, 'logo') : card.logo_url;
                            await adminShopCard(id, { ...card, logo_url });
                            setCardFor(null);
                          });
                        }}
                      />
                      <Button title="Cancel" variant="secondary" style={{ flex: 1, height: 44 }} onPress={() => setCardFor(null)} />
                    </View>
                    <Text style={[s.small, { marginTop: 6 }]}>New and re-made videos use these details. Videos already made keep the old ones.</Text>
                  </View>
                )}
                <View style={[s.row, { marginTop: 10 }]}>
                  {u.status !== 'approved' && (
                    <Button
                      title="Approve"
                      icon="checkmark"
                      disabled={!!busy}
                      busy={busy === `s-${u.id}`}
                      onPress={() => act(`s-${u.id}`, () => adminShop(u.id, true))}
                      style={{ flex: 1, marginRight: 10, height: 44 }}
                    />
                  )}
                  {u.status !== 'rejected' && (
                    <Button
                      title={u.status === 'approved' ? 'Remove shop price' : 'Reject'}
                      variant="secondary"
                      disabled={!!busy}
                      busy={busy === `r-${u.id}`}
                      onPress={() => act(`r-${u.id}`, () => adminShop(u.id, false))}
                      style={{ flex: 1, height: 44 }}
                    />
                  )}
                </View>
                {u.kind !== 'customer' && (
                  <Pressable
                    hitSlop={6}
                    disabled={!!busy}
                    style={{ marginTop: 10 }}
                    onPress={async () => {
                      if (await confirm(`Delete ${u.shop_name || 'this shop'}?`, 'The shop and all its finished orders are removed for good. A shop with an order in progress or held cannot be deleted.', 'Delete shop'))
                        act(`d-${u.id}`, () => adminDeleteShop(u.id));
                    }}
                  >
                    <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.danger }}>{busy === `d-${u.id}` ? 'Deleting…' : 'Delete shop'}</Text>
                  </Pressable>
                )}
              </Row>
            ))}
          </View>
        ) : tab === 'promos' ? (
          <>
            <Text style={[s.section, { marginBottom: 10 }]}>New promo code</Text>
            <View style={[s.panel, { paddingBottom: 4 }]}>
              <Field label="Code" value={code} onChange={(v) => setCode(v.toUpperCase())} hint="FAMILY100" caps />
              <Field label="Discount %" value={pct} onChange={setPct} keyboard="number-pad" note="100 makes the video free." />
              <Field label="How many times it can be used" value={maxUses} onChange={setMaxUses} keyboard="number-pad" hint="Leave empty for no limit" />
              <Field label="Last day (optional)" value={expires} onChange={setExpires} hint="2027-03-31" autoCap="none" />
              <Field label="Note for yourself" value={note} onChange={setNote} hint="For cousins" autoCap="sentences" />
              <Button
                title="Save promo code"
                disabled={code.length < 3 || !!busy}
                busy={busy === 'promo'}
                onPress={() =>
                  act('promo', async () => {
                    await adminSavePromo({
                      code,
                      discount_pct: Number(pct) || 100,
                      max_uses: maxUses ? Number(maxUses) : null,
                      expires_at: expires ? `${expires}T23:59:59` : undefined,
                      note,
                    });
                    setCode('');
                    setMaxUses('');
                    setExpires('');
                    setNote('');
                  })
                }
                style={{ marginBottom: 12 }}
              />
            </View>
            <Text style={[s.section, { marginTop: 22, marginBottom: 10 }]}>Promo codes</Text>
            <View style={[s.panel, { paddingVertical: 0 }]}>
              {data.promos.length === 0 && <Text style={[s.muted, { paddingVertical: 16 }]}>No promo codes yet.</Text>}
              {data.promos.map((p, i) => (
                <Row key={p.code} first={i === 0}>
                  <View style={[s.row, { justifyContent: 'space-between' }]}>
                    <Text style={[s.body, { fontFamily: F.bold, letterSpacing: 1 }]} selectable>
                      {p.code}
                    </Text>
                    <Badge label={p.active ? `${p.discount_pct}% off` : 'Turned off'} tone={p.active ? 'green' : 'grey'} />
                  </View>
                  <Text style={s.small}>
                    Used {p.used}
                    {p.max_uses != null ? ` of ${p.max_uses}` : ''} times
                    {p.expires_at ? ` · until ${new Date(p.expires_at).toLocaleDateString()}` : ''}
                    {p.note ? ` · ${p.note}` : ''}
                  </Text>
                  <Pressable
                    onPress={() => act(`p-${p.code}`, () => adminPromoActive(p.code, !p.active))}
                    disabled={!!busy}
                    hitSlop={6}
                  >
                    <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon, marginTop: 6 }}>{p.active ? 'Turn off' : 'Turn on'}</Text>
                  </Pressable>
                </Row>
              ))}
            </View>
          </>
        ) : tab === 'requests' ? (
          <>
            <Text style={[s.small, { marginBottom: 10 }]}>Special invitation requests from the contact form, newest and unanswered first.</Text>
            <View style={[s.panel, { paddingVertical: 0 }]}>
              {(reqs ?? []).map((r, i) => (
                <Row key={r.id} first={i === 0}>
                  <View style={[s.row, { justifyContent: 'space-between' }]}>
                    <Text style={[s.body, { fontFamily: F.semi, flex: 1, paddingRight: 8 }]}>{r.kind}: {r.name}</Text>
                    <Badge label={r.status === 'new' ? 'New' : r.status === 'contacted' ? 'Contacted' : 'Done'} tone={r.status === 'new' ? 'gold' : r.status === 'done' ? 'green' : 'grey'} />
                  </View>
                  <Text style={s.small}>{when(r.created_at)}{r.contact_pref ? ` · prefers ${r.contact_pref}` : ''}</Text>
                  <Text style={[s.small, { marginTop: 4 }]}>
                    {[r.phone, r.email, r.city, r.language, r.event_date && `Date: ${r.event_date}`, r.budget && `Budget: ${r.budget}`].filter(Boolean).join(' · ')}
                  </Text>
                  <Text style={[s.body, { marginTop: 6 }]}>{r.details}</Text>
                  <View style={[s.row, { marginTop: 10, flexWrap: 'wrap' }]}>
                    {!!r.phone && (
                      <View style={{ marginRight: 8, marginBottom: 6 }}>
                        <Button
                          title="WhatsApp"
                          variant="whatsapp"
                          icon="logo-whatsapp"
                          onPress={() => Linking.openURL(`https://wa.me/${r.phone.replace(/\D/g, '')}`)}
                        />
                      </View>
                    )}
                    {r.status !== 'contacted' && (
                      <View style={{ marginRight: 8, marginBottom: 6 }}>
                        <Button title="Mark contacted" variant="secondary" onPress={async () => { await adminRequestStatus(r.id, 'contacted'); setReqs(await adminRequests()); load(); }} />
                      </View>
                    )}
                    {r.status !== 'done' && (
                      <View style={{ marginBottom: 6 }}>
                        <Button title="Mark done" variant="secondary" onPress={async () => { await adminRequestStatus(r.id, 'done'); setReqs(await adminRequests()); load(); }} />
                      </View>
                    )}
                  </View>
                </Row>
              ))}
              {reqs && reqs.length === 0 && <Text style={[s.muted, { paddingVertical: 16 }]}>No requests yet.</Text>}
              {!reqs && <Text style={[s.muted, { paddingVertical: 16 }]}>Loading…</Text>}
            </View>
          </>
        ) : tab === 'setup' ? (
          <>
            <Text style={[s.small, { marginBottom: 10 }]}>
              Each feature switches on by itself once its settings are added in Vercel (Settings, Environment Variables) and the site is redeployed.
            </Text>
            <View style={[s.panel, { paddingVertical: 0 }]}>
              {(setup ?? []).map((it, i) => (
                <Row key={it.key} first={i === 0}>
                  <View style={[s.row, { justifyContent: 'space-between' }]}>
                    <Text style={[s.body, { fontFamily: F.semi, flex: 1, paddingRight: 8 }]}>{it.label}</Text>
                    <Badge label={it.on ? 'On' : 'Off'} tone={it.on ? 'green' : 'gold'} />
                  </View>
                  {!it.on && <Text style={s.small}>Needs: {it.needs}</Text>}
                </Row>
              ))}
              {!setup && <Text style={[s.muted, { paddingVertical: 16 }]}>Loading…</Text>}
            </View>
          </>
        ) : tab === 'numbers' ? (
          <>
            <Text style={[s.small, { marginBottom: 10 }]}>Last 30 days. People are counted once per device.</Text>
            <View style={[s.panel, { paddingVertical: 0 }]}>
              {funnel
                ? ([
                    ['Visited the app', funnel.visits],
                    ['Opened a design', funnel.designs_opened],
                    ['Watched a preview', funnel.previews_played],
                    ['Videos ordered', funnel.orders],
                    ['Paid or free', funnel.paid_or_free],
                    ['Videos ready', funnel.videos_ready],
                    ['People who shared', funnel.shared],
                  ] as [string, number][]).map(([label, n], i) => (
                    <Row key={label} first={i === 0}>
                      <View style={[s.row, { justifyContent: 'space-between' }]}>
                        <Text style={s.body}>{label}</Text>
                        <Text style={[s.body, { fontFamily: F.semi }]}>{n}</Text>
                      </View>
                    </Row>
                  ))
                : <Text style={[s.muted, { paddingVertical: 16 }]}>Loading…</Text>}
            </View>
          </>
        ) : (
          <View style={[s.panel, { paddingVertical: 0 }]}>
            {data.orders.length === 0 && <Text style={[s.muted, { paddingVertical: 16 }]}>No videos yet.</Text>}
            {data.orders.map((o, i) => (
              <Row key={o.id} first={i === 0}>
                <View style={[s.row, { justifyContent: 'space-between' }]}>
                  <Text style={[s.body, { fontFamily: F.semi }]}>
                    {o.category} · {o.template}
                  </Text>
                  <Badge label={o.pay_status === 'paid' ? `Paid ₹${o.price}` : o.pay_status} tone={payTone(o)} />
                </View>
                <Text style={s.small}>
                  {when(o.created_at)} · {o.status}
                  {o.promo_code ? ` · promo ${o.promo_code}` : ''}
                  {o.error ? ` · ${o.error}` : ''}
                </Text>
                {(!!o.preview_url || !!o.final_url || o.status === 'ready' || o.status === 'failed') && (
                  <View style={[s.row, { marginTop: 6, gap: 16, flexWrap: 'wrap' }]}>
                    {!!o.preview_url && (
                      <Pressable onPress={() => Linking.openURL(o.preview_url!)} hitSlop={6}>
                        <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon }}>Watch preview</Text>
                      </Pressable>
                    )}
                    {!!o.final_url && (
                      <Pressable onPress={() => Linking.openURL(o.final_url!)} hitSlop={6}>
                        <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon }}>Watch full video</Text>
                      </Pressable>
                    )}
                    {(o.status === 'ready' || o.status === 'failed') && (
                      <Pressable
                        disabled={!!busy}
                        hitSlop={6}
                        onPress={() => startRemake(o.id)}
                      >
                        <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon }}>
                          {busy === `re-${o.id}` ? 'Queuing…' : 'Make again'}
                        </Text>
                      </Pressable>
                    )}
                  </View>
                )}
                {remakeBox(o)}
              </Row>
            ))}
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}
