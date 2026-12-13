import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useMemo, useState } from 'react';
import { Image, Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { getOrder } from '../api';
import { Badge, Chip, Header, IconButton, type IconName } from '../components';
import { useInstallPrompt } from '../platform/install';
import { confirm } from '../platform/notify';
import { TemplateGrid } from '../TemplateGrid';
import { C, F, s } from '../theme';
import type { AppConfig, Category, HistoryItem, Order, ShopUser, TemplateInfo } from '../types';

type Sort = 'featured' | 'az';
type Pick = '' | 'featured' | 'new' | 'animated';

function statusBadge(o?: Order) {
  if (!o) return null;
  if (o.status === 'queued') return <Badge label="In queue" tone="grey" />;
  if (o.status === 'rendering') return <Badge label="Being made" tone="grey" />;
  if (o.status === 'failed') return <Badge label="Failed" tone="red" />;
  if (o.pay_status === 'paid') return <Badge label="Ready to download" tone="green" />;
  if (o.pay_status === 'submitted') return <Badge label="Payment checking" tone="gold" />;
  return <Badge label="Preview ready" tone="gold" />;
}

const PAGE = 30;
const THEME_ORDER = ['Stories', 'Floral & pastel', 'Mughal & royal', 'Night & gold', 'Sketch', 'Colourful', 'Family scenes', 'Classic'];
const FUNCTION_ORDER = ['Nikah', 'Mehndi', 'Haldi', 'Sangeet', 'Baraat', 'Valima', 'Rukhsati'];
const FUNCTION_LABEL: Record<string, string> = { Sangeet: 'Dholki & Sangeet' };
const indexOr = (list: string[], v: string) => (list.includes(v) ? list.indexOf(v) : list.length);

export function HomeScreen(props: {
  categories: Category[];
  templates: TemplateInfo[] | null;
  category: string;
  onCategory: (id: string) => void;
  history: HistoryItem[];
  config: AppConfig | null;
  shop: ShopUser | null;
  onPickTemplate: (t: TemplateInfo) => void;
  onOpen: (item: HistoryItem) => void;
  onDelete: (item: HistoryItem) => void;
  onAccount: () => void;
}) {
  const { history, templates, categories, category, config, shop } = props;
  const inst = useInstallPrompt();
  const [theme, setTheme] = useState<string>('');
  const [pick, setPick] = useState<Pick>('');
  const [fn, setFn] = useState<string>('');
  const [query, setQuery] = useState('');
  const [limit, setLimit] = useState(PAGE);
  const [sort, setSort] = useState<Sort>('featured');
  const [orders, setOrders] = useState<Record<string, Order>>({});

  // status of the latest videos, so people coming back can see which ones are ready
  const recentIds = history.slice(0, 10).map((h) => h.id).join(',');
  useEffect(() => {
    if (!recentIds) return;
    let live = true;
    Promise.all(recentIds.split(',').map((id) => getOrder(id).catch(() => null))).then((list) => {
      if (live) setOrders(Object.fromEntries(list.filter((o): o is Order => !!o).map((o) => [o.id, o])));
    });
    return () => {
      live = false;
    };
  }, [recentIds]);
  const cat = categories.find((c) => c.id === category) ?? categories[0];
  const thumb = (id?: string) => templates?.find((t) => t.id === id)?.preview_url;

  const inCategory = useMemo(
    () => (templates ? templates.filter((t) => (t.category ?? 'marriage') === cat?.id) : null),
    [templates, cat?.id]
  );
  // colour versions of one design share a group: the list shows one card per group
  const groups = useMemo(() => {
    const m = new Map<string, TemplateInfo[]>();
    for (const t of inCategory ?? []) {
      const g = t.group ?? t.id;
      m.set(g, [...(m.get(g) ?? []), t]);
    }
    for (const [g, list] of m) list.sort((a, b) => Number(b.id === g) - Number(a.id === g) || (a.order ?? 100) - (b.order ?? 100));
    return m;
  }, [inCategory]);
  const variantsOf = (t: TemplateInfo) => groups.get(t.group ?? t.id) ?? [t];
  const themes = useMemo(
    () => THEME_ORDER.filter((th) => (inCategory ?? []).some((t) => t.theme === th)),
    [inCategory],
  );
  const functions = useMemo(
    () => FUNCTION_ORDER.filter((f) => (inCategory ?? []).some((t) => t.events?.includes(f))),
    [inCategory],
  );
  const matching = useMemo(() => {
    if (!inCategory) return null;
    const q = query.trim().toLowerCase();
    const num = /^(qin)?\s*0*(\d+)$/.exec(q);
    const hit = (t: TemplateInfo) =>
      !q ||
      (num
        ? Number((t.code ?? '').slice(3)) === Number(num[2])
        : [t.title, t.code, t.description, t.theme, t.colour, ...(t.tags ?? [])].some((v) => (v ?? '').toLowerCase().includes(q)));
    const cards: TemplateInfo[] = [];
    for (const members of groups.values()) {
      const first = members[0];
      if (theme && first.theme !== theme) continue;
      if (pick === 'featured' && !members.some((m) => m.featured)) continue;
      if (pick === 'new' && !members.some((m) => m.new)) continue;
      if (pick === 'animated' && !first.animated) continue;
      if (fn && !first.events?.includes(fn)) continue;
      // a search for one colour's style number shows that colour; otherwise the original
      const card = q ? members.find(hit) : first;
      if (card) cards.push(card);
    }
    if (sort === 'az') return cards.sort((a, b) => a.title.localeCompare(b.title));
    // Featured: the hand-picked designs first, then the newest, then take turns between themes so the
    // next screen shows one of each
    const rank = (t: TemplateInfo) => t.featured_rank ?? 999;
    const top = cards.filter((c) => c.featured).sort((a, b) => rank(a) - rank(b));
    const fresh = cards
      .filter((c) => !c.featured && c.new)
      .sort((a, b) => (b.added ?? '').localeCompare(a.added ?? '') || (a.order ?? 100) - (b.order ?? 100));
    const rest = cards.filter((c) => !c.featured && !c.new);
    const byTheme = new Map<string, TemplateInfo[]>();
    for (const c of rest.sort((a, b) => (a.order ?? 100) - (b.order ?? 100))) {
      const k = c.theme ?? '';
      byTheme.set(k, [...(byTheme.get(k) ?? []), c]);
    }
    const lanes = [...byTheme.entries()]
      .sort((a, b) => indexOr(THEME_ORDER, a[0]) - indexOr(THEME_ORDER, b[0]))
      .map((e) => e[1]);
    const out: TemplateInfo[] = [...top, ...fresh];
    for (let i = 0; out.length < cards.length; i++) for (const lane of lanes) if (lane[i]) out.push(lane[i]);
    return out;
  }, [inCategory, groups, theme, pick, fn, sort, query]);
  const picks = useMemo(
    () =>
      ([
        ['featured', 'Featured', 'star-outline'],
        ['new', 'New', 'sparkles-outline'],
        ['animated', 'Animated', 'film-outline'],
      ] as const).filter(([k]) => (inCategory ?? []).some((t) => t[k])),
    [inCategory],
  );
  // a long list loads a page at a time
  useEffect(() => setLimit(PAGE), [theme, pick, fn, query, sort, category]);
  const shown = useMemo(() => (matching ? matching.slice(0, limit) : null), [matching, limit]);

  const isCustomer = shop?.kind === 'customer';
  const shopPrice = shop?.status === 'approved' && !isCustomer;
  const price = config ? (shopPrice ? config.prices.shop : config.prices.customer) : null;
  const offerOpen = !!config?.free_first?.open;
  const untilText = config?.free_first?.until
    ? new Date(`${config.free_first.until}T12:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'long' })
    : '';

  return (
    <SafeAreaView style={s.screen} edges={['top', 'left', 'right']}>
      <Header
        brand
        right={<IconButton icon={shop && !isCustomer ? 'storefront-outline' : 'person-circle-outline'} label="Account" onPress={props.onAccount} />}
      />
      <ScrollView contentContainerStyle={[s.column, s.scroll]}>
        {inst.show && (
          <View style={[s.row, { backgroundColor: C.goldSoft, borderRadius: 12, padding: 12, marginBottom: 18 }]}>
            <Ionicons name="phone-portrait-outline" size={22} color={C.gold} />
            <Text style={[s.small, { flex: 1, color: C.ink, marginHorizontal: 10 }]}>
              {inst.canPrompt
                ? 'Add Quick Invitations to your home screen.'
                : inst.isIOS
                  ? 'Add to your home screen: tap Share, then “Add to Home Screen”.'
                  : 'Add to your home screen: tap ⋮, then “Install app”.'}
            </Text>
            {inst.canPrompt && (
              <Pressable onPress={inst.install} hitSlop={8} accessibilityRole="button">
                <Text style={{ fontFamily: F.bold, color: C.maroon, fontSize: 14, paddingHorizontal: 6 }}>Install</Text>
              </Pressable>
            )}
            <IconButton icon="close" label="Dismiss" onPress={inst.dismiss} color={C.muted} />
          </View>
        )}

        <Text style={s.display}>Video invitations for every celebration</Text>
        <Text style={[s.muted, { marginTop: 8, marginBottom: 20 }]}>
          Pick the occasion and a design, type the details or let our AI read your printed card, and share the video on WhatsApp.
          {price != null && config?.payments_open ? ` Preview free, ₹${price} to download${shopPrice ? ' (shop price)' : ''}.` : ' Preview free.'}
        </Text>
        {offerOpen && !shop ? (
          <Pressable accessibilityRole="button" onPress={props.onAccount} style={[s.panel, { marginTop: -6, marginBottom: 18, borderColor: C.gold }]}>
            <Text style={[s.body, { fontFamily: F.semi, color: C.maroon }]}>Sign up and get your first video free</Text>
            <Text style={[s.small, { marginTop: 2 }]}>
              Launch offer{untilText ? ` till ${untilText}` : ''}. Takes a minute: your name, mobile number and a password. Tap to sign up.
            </Text>
          </Pressable>
        ) : offerOpen && isCustomer && shop?.free_available ? (
          <View style={[s.panel, { marginTop: -6, marginBottom: 18, borderColor: C.gold }]}>
            <Text style={[s.body, { fontFamily: F.semi, color: C.maroon }]}>Your first video is free</Text>
            <Text style={[s.small, { marginTop: 2 }]}>
              Make your invitation while you are signed in{untilText ? ` (offer till ${untilText})` : ''}; there is nothing to pay.
            </Text>
          </View>
        ) : null}

        {/* occasions */}
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', marginHorizontal: -5, marginBottom: 18 }}>
          {categories.map((c) => {
            const on = c.id === cat?.id;
            return (
              <View key={c.id} style={{ width: '50%', padding: 5 }}>
                <Pressable
                  accessibilityRole="button"
                  accessibilityState={{ selected: on }}
                  onPress={() => {
                    setTheme('');
                    setPick('');
                    setFn('');
                    props.onCategory(c.id);
                  }}
                  style={({ pressed }) => ({
                    padding: 12,
                    borderRadius: 14,
                    borderWidth: 1,
                    borderColor: on ? C.maroon : C.line,
                    backgroundColor: on ? C.maroon : pressed ? C.line : C.surface,
                  })}
                >
                  <View
                    style={{
                      width: 34,
                      height: 34,
                      borderRadius: 17,
                      alignItems: 'center',
                      justifyContent: 'center',
                      backgroundColor: on ? 'rgba(255,255,255,0.14)' : C.goldSoft,
                      marginBottom: 8,
                    }}
                  >
                    <Ionicons name={(c.icon ?? 'sparkles-outline') as IconName} size={19} color={on ? '#E9CF96' : C.gold} />
                  </View>
                  <View>
                    <Text numberOfLines={1} style={{ fontFamily: F.semi, fontSize: 15, color: on ? '#fff' : C.ink }}>
                      {c.title}
                    </Text>
                    {!!c.subtitle && (
                      <Text numberOfLines={1} style={{ fontFamily: F.body, fontSize: 12, color: on ? '#EBD9DB' : C.muted }}>
                        {c.subtitle}
                      </Text>
                    )}
                  </View>
                </Pressable>
              </View>
            );
          })}
        </View>

        <View style={[s.row, { justifyContent: 'space-between', marginBottom: 10 }]}>
          <Text style={s.section}>{cat ? `${cat.title} designs` : 'Designs'}</Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={sort === 'az' ? 'Sorted A to Z. Sort by featured' : 'Sorted by featured. Sort A to Z'}
            onPress={() => setSort(sort === 'az' ? 'featured' : 'az')}
            hitSlop={8}
            style={s.row}
          >
            <Ionicons name="swap-vertical" size={16} color={C.maroon} />
            <Text style={{ fontFamily: F.semi, fontSize: 13, color: C.maroon, marginLeft: 4 }}>
              {sort === 'az' ? 'A–Z' : 'Featured'}
            </Text>
          </Pressable>
        </View>
        {(inCategory?.length ?? 0) > 8 && (
          <View
            style={[s.row, { borderWidth: 1, borderColor: C.line, borderRadius: 12, paddingHorizontal: 12,
                             backgroundColor: C.surface, marginBottom: 12 }]}
          >
            <Ionicons name="search" size={18} color={C.muted} />
            <TextInput
              value={query}
              onChangeText={setQuery}
              placeholder="Search by style number or name, e.g. QIN012"
              placeholderTextColor={C.faint}
              autoCapitalize="none"
              autoCorrect={false}
              returnKeyType="search"
              accessibilityLabel="Search designs"
              style={{ flex: 1, paddingVertical: 11, paddingHorizontal: 8, fontFamily: F.body, fontSize: 15, color: C.ink }}
            />
            {!!query && (
              <Pressable onPress={() => setQuery('')} hitSlop={10} accessibilityLabel="Clear search">
                <Ionicons name="close-circle" size={18} color={C.muted} />
              </Pressable>
            )}
          </View>
        )}
        {(themes.length > 1 || picks.length > 0) && (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }} contentContainerStyle={{ paddingRight: 8 }}>
            <Chip label="All styles" on={!theme && !pick} onPress={() => { setTheme(''); setPick(''); }} />
            {picks.map(([k, label, icon]) => (
              <Chip key={k} label={label} icon={icon} on={pick === k}
                    onPress={() => { setTheme(''); setPick(pick === k ? '' : k); }} />
            ))}
            {themes.length > 1 && themes.map((t) => (
              <Chip key={t} label={t} on={theme === t} onPress={() => { setPick(''); setTheme(theme === t ? '' : t); }} />
            ))}
          </ScrollView>
        )}
        {functions.length > 1 && (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 14 }} contentContainerStyle={{ paddingRight: 8, alignItems: 'center' }}>
            <Text style={[s.small, { marginRight: 8 }]}>For</Text>
            <Chip label="Any function" on={!fn} onPress={() => setFn('')} />
            {functions.map((f) => (
              <Chip key={f} label={FUNCTION_LABEL[f] ?? f} on={fn === f} onPress={() => setFn(fn === f ? '' : f)} />
            ))}
          </ScrollView>
        )}
        {shown && shown.length === 0 ? (
          <View style={[s.panel, { alignItems: 'center', paddingVertical: 28, marginBottom: 16 }]}>
            <Ionicons name="color-palette-outline" size={28} color={C.gold} />
            {query || theme || pick || fn ? (
              <>
                <Text style={[s.body, { fontFamily: F.semi, marginTop: 8 }]}>No designs match</Text>
                <Text style={[s.small, { marginTop: 2, textAlign: 'center' }]}>
                  Check the style number, or clear the search and filters to see every design.
                </Text>
              </>
            ) : (
              <>
                <Text style={[s.body, { fontFamily: F.semi, marginTop: 8 }]}>No {cat?.title.toLowerCase()} designs yet</Text>
                <Text style={[s.small, { marginTop: 2, textAlign: 'center' }]}>New designs appear here as soon as they are added.</Text>
              </>
            )}
          </View>
        ) : (
          <>
            <TemplateGrid templates={shown} onPick={props.onPickTemplate} variants={variantsOf} />
            {!!matching && matching.length > limit && (
              <Pressable
                onPress={() => setLimit(limit + PAGE)}
                style={[s.row, { justifyContent: 'center', paddingVertical: 14, borderWidth: 1, borderColor: C.line,
                                 borderRadius: 12, marginTop: 4, marginBottom: 8 }]}
                accessibilityRole="button"
              >
                <Text style={{ fontFamily: F.semi, fontSize: 14, color: C.maroon }}>
                  Show more designs ({matching.length - limit} more)
                </Text>
              </Pressable>
            )}
          </>
        )}

        {history.length > 0 && (
          <View style={{ marginTop: 16 }}>
            <Text style={[s.section, { marginBottom: 12 }]}>Your videos</Text>
            <View style={[s.panel, { padding: 0 }]}>
              {history.map((h, i) => (
                <Pressable
                  key={h.id}
                  onPress={() => props.onOpen(h)}
                  onLongPress={async () => {
                    if (await confirm('Remove from this list?', h.title, 'Remove')) props.onDelete(h);
                  }}
                  style={({ pressed }) => [
                    s.row,
                    { padding: 12, borderTopWidth: i === 0 ? 0 : 1, borderTopColor: C.line, backgroundColor: pressed ? C.bg : 'transparent' },
                  ]}
                >
                  {thumb(h.template) ? (
                    <Image source={{ uri: thumb(h.template) }} style={{ width: 32, height: 56, borderRadius: 6 }} />
                  ) : (
                    <View style={{ width: 32, height: 56, borderRadius: 6, backgroundColor: C.goldSoft }} />
                  )}
                  <View style={{ flex: 1, marginLeft: 12 }}>
                    <Text numberOfLines={1} style={{ fontFamily: F.semi, fontSize: 15, color: C.ink }}>
                      {h.title}
                    </Text>
                    <Text style={s.small}>
                      {categories.find((c) => c.id === h.category)?.title ?? ''} ·{' '}
                      {new Date(h.createdAt).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}
                    </Text>
                    {!!orders[h.id] && <View style={{ marginTop: 4 }}>{statusBadge(orders[h.id])}</View>}
                  </View>
                  <Ionicons name="chevron-forward" size={18} color={C.faint} />
                </Pressable>
              ))}
            </View>
            <Text style={[s.small, { marginTop: 8 }]}>Press and hold a video to remove it from this list.</Text>
          </View>
        )}
        <Text style={{ fontFamily: F.body, fontSize: 12, color: C.faint, textAlign: 'center', marginTop: 22, marginBottom: 8 }}>
          AI-enabled: your invitation video is made with the help of AI.
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}
