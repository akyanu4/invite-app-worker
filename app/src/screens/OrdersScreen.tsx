import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useState } from 'react';
import { Image, Pressable, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { getOrder } from '../api';
import { Badge, Header } from '../components';
import { confirm } from '../platform/notify';
import { C, F, s } from '../theme';
import type { Category, HistoryItem, Order, TemplateInfo } from '../types';

function statusBadge(o?: Order) {
  if (!o) return null;
  if (o.status === 'queued') return <Badge label="In queue" tone="grey" />;
  if (o.status === 'rendering') return <Badge label="Being made" tone="grey" />;
  if (o.status === 'failed') return <Badge label="Failed" tone="red" />;
  if (o.pay_status === 'paid') return <Badge label="Ready to download" tone="green" />;
  if (o.pay_status === 'submitted') return <Badge label="Payment checking" tone="gold" />;
  return <Badge label="Preview ready" tone="gold" />;
}

/** All the videos this person has ordered, newest first, with where each one stands. */
export function OrdersScreen(props: {
  history: HistoryItem[];
  templates: TemplateInfo[] | null;
  categories: Category[];
  onBack: () => void;
  onOpen: (item: HistoryItem) => void;
  onDelete: (item: HistoryItem) => void;
}) {
  const { history, templates, categories } = props;
  const [orders, setOrders] = useState<Record<string, Order>>({});
  const ids = history.slice(0, 40).map((h) => h.id).join(',');
  useEffect(() => {
    if (!ids) return;
    let live = true;
    Promise.all(ids.split(',').map((id) => getOrder(id).catch(() => null))).then((list) => {
      if (live) setOrders(Object.fromEntries(list.filter((o): o is Order => !!o).map((o) => [o.id, o])));
    });
    return () => {
      live = false;
    };
  }, [ids]);
  const thumb = (id?: string) => templates?.find((t) => t.id === id)?.preview_url;

  return (
    <SafeAreaView style={s.screen} edges={['top', 'left', 'right']}>
      <Header title="My videos" onBack={props.onBack} />
      <ScrollView contentContainerStyle={[s.column, s.scroll]}>
        {history.length === 0 ? (
          <Text style={[s.muted, { marginTop: 24, textAlign: 'center' }]}>No videos yet. Pick a design on the home page to make your first one.</Text>
        ) : (
          <>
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
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}
