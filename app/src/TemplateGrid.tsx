import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import { Image, Pressable, Text, View } from 'react-native';
import { PreviewVideo } from './PreviewVideo';
import { C, F } from './theme';
import type { TemplateInfo } from './types';

const GAP = 10;

/** Three small looping video boxes per row. */
export function TemplateGrid(props: {
  templates: TemplateInfo[] | null;
  selected?: string;
  onPick: (t: TemplateInfo) => void;
  /** Colour versions of a design, shown as dots under its name. */
  variants?: (t: TemplateInfo) => TemplateInfo[];
}) {
  const list = props.templates;
  if (!list) {
    return (
      <View style={{ flexDirection: 'row', marginHorizontal: -GAP / 2 }}>
        {[0, 1, 2].map((i) => (
          <View key={i} style={{ width: '33.333%', paddingHorizontal: GAP / 2 }}>
            <View style={{ aspectRatio: 9 / 16, borderRadius: 10, backgroundColor: C.line }} />
            <View style={{ height: 10, width: '70%', borderRadius: 5, backgroundColor: C.line, marginTop: 8 }} />
          </View>
        ))}
      </View>
    );
  }
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', marginHorizontal: -GAP / 2 }}>
      {list.map((t) => {
        const on = t.id === props.selected;
        return (
          <Pressable
            key={t.id}
            accessibilityRole="button"
            accessibilityLabel={`${t.code ? `${t.code} ` : ''}${t.title} design${t.featured ? ', featured' : t.new ? ', new' : ''}${t.animated ? ', animated' : ''}`}
            onPress={() => props.onPick(t)}
            style={({ pressed }) => ({ width: '33.333%', paddingHorizontal: GAP / 2, marginBottom: 16, opacity: pressed ? 0.8 : 1 })}
          >
            <View
              style={{
                aspectRatio: 9 / 16,
                borderRadius: 10,
                overflow: 'hidden',
                backgroundColor: C.line,
                borderWidth: on ? 2 : 0,
                borderColor: C.maroon,
              }}
            >
              {t.preview_video_url ? (
                <PreviewVideo uri={t.preview_video_url} poster={t.preview_url} style={{ width: '100%', height: '100%' }} />
              ) : t.preview_url ? (
                <Image source={{ uri: t.preview_url }} style={{ width: '100%', height: '100%' }} resizeMode="cover" />
              ) : null}
              {(t.featured || t.new) && (
                <View
                  style={{ position: 'absolute', bottom: 6, left: 6, flexDirection: 'row', alignItems: 'center', borderRadius: 6,
                           paddingHorizontal: 6, paddingVertical: 2, backgroundColor: t.featured ? C.gold : C.maroon }}
                >
                  {t.featured && <Ionicons name="star" size={10} color="#fff" style={{ marginRight: 3 }} />}
                  <Text style={{ fontFamily: F.bold, fontSize: 10, letterSpacing: 0.3, color: '#fff' }}>{t.featured ? 'Featured' : 'New'}</Text>
                </View>
              )}
              {t.animated && (
                <View
                  accessibilityLabel="Animated"
                  style={{ position: 'absolute', bottom: 6, right: 6, width: 22, height: 22, borderRadius: 11, alignItems: 'center',
                           justifyContent: 'center', backgroundColor: 'rgba(0,0,0,0.45)' }}
                >
                  <Ionicons name="film-outline" size={12} color="#fff" />
                </View>
              )}
            </View>
            {!!t.code && (
              <Text style={{ marginTop: 7, fontFamily: F.semi, fontSize: 11, letterSpacing: 0.4, color: C.gold }}>{t.code}</Text>
            )}
            <Text numberOfLines={1} style={{ marginTop: t.code ? 1 : 7, fontFamily: on ? F.bold : F.semi, fontSize: 13, color: on ? C.maroon : C.ink }}>
              {t.title}
            </Text>
            {(() => {
              const vs = props.variants?.(t) ?? [];
              if (vs.length < 2) return null;
              return (
                <View style={{ flexDirection: 'row', alignItems: 'center', marginTop: 5 }} accessibilityLabel={`${vs.length} colours`}>
                  {vs.slice(0, 6).map((v) => (
                    <View
                      key={v.id}
                      style={{ width: 11, height: 11, borderRadius: 6, marginRight: 4, backgroundColor: v.swatch ?? C.gold,
                               borderWidth: v.id === t.id ? 1.5 : 0, borderColor: C.ink }}
                    />
                  ))}
                  {vs.length > 6 && <Text style={{ fontFamily: F.body, fontSize: 11, color: C.muted }}>+{vs.length - 6}</Text>}
                </View>
              );
            })()}
          </Pressable>
        );
      })}
    </View>
  );
}
