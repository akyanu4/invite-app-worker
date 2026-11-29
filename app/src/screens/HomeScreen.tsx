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
  const [tag, setTag] = useState<string>('');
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
  // "Story" (illustrated end to end) comes first, the rest A-Z
  const tags = useMemo(
    () => [...new Set((inCategory ?? []).flatMap((t) => t.tags ?? []))].sort((a, b) => Number(b === 'Story') - Number(a === 'Story') || a.localeCompare(b)),
    [inCategory],
  );
  const matching = useMemo(() => {
    if (!inCategory) return null;
    let list = tag ? inCategory.filter((t) => t.tags?.includes(tag)) : [...inCategory];
    const q = query.trim().toLowerCase();
    if (q) {
      // a style number: "QIN012", "qin 12" or just "12"
      const num = /^(qin)?\s*0*(\d+)$/.exec(q);
      list = num
        ? list.filter((t) => Number((t.code ?? '').slice(3)) === Number(num[2]))
        : list.filter((t) =>
            [t.title, t.code, t.description, ...(t.tags ?? [])].some((v) => (v ?? '').toLowerCase().includes(q)),
          );
    }
    return list.sort((a, b) => (sort === 'az' ? a.title.localeCompare(b.title) : (a.order ?? 100) - (b.order ?? 100)));
  }, [inCategory, tag, sort, query]);
  // a long list loads a page at a time
  useEffect(() => setLimit(PAGE), [tag, query, sort, category]);
  const shown = useMemo(() => (matching ? matching.slice(0, limit) : null), [matching, limit]);

  const shopPrice = shop?.status === 'approved';
  const price = config ? (shopPrice ? config.prices.shop : config.prices.customer) : null;

  return (
    <SafeAreaView style={s.screen} edges={['top', 'left', 'right']}>
      <Header
        brand
        right={<IconButton icon={shop ? 'storefront-outline' : 'person-circle-outline'} label="Account" onPress={props.onAccount} />}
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
          {price != null ? ` Preview free, ₹${price} to download${shopPrice ? ' (shop price)' : ''}.` : ''}
        </Text>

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
                    setTag('');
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
        {tags.length > 1 && (inCategory?.length ?? 0) > 1 && (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 14 }} contentContainerStyle={{ paddingRight: 8 }}>
            <Chip label="All styles" on={!tag} onPress={() => setTag('')} />
            {tags.map((t) => (
              <Chip key={t} label={t} on={tag === t} onPress={() => setTag(tag === t ? '' : t)} />
            ))}
          </ScrollView>
        )}
        {shown && shown.length === 0 ? (
          <View style={[s.panel, { alignItems: 'center', paddingVertical: 28, marginBottom: 16 }]}>
            <Ionicons name="color-palette-outline" size={28} color={C.gold} />
            {query || tag ? (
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
            <TemplateGrid templates={shown} onPick={props.onPickTemplate} />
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
      </ScrollView>
    </SafeAreaView>
  );
}
