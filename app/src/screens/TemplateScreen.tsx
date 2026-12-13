import { Ionicons } from '@expo/vector-icons';
import { VideoView, useVideoPlayer } from 'expo-video';
import { track } from '../api';
import React, { useEffect, useState } from 'react';
import { Image, Pressable, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button, Header } from '../components';
import { PreviewVideo } from '../PreviewVideo';
import { C, F, s } from '../theme';
import type { Category, TemplateInfo } from '../types';

/** The full sample video, with sound and the player's controls. */
function SamplePlayer(props: { uri: string }) {
  const player = useVideoPlayer(props.uri, (p) => {
    p.loop = false;
    p.play();
  });
  useEffect(() => {
    const sub = player.addListener('statusChange', ({ status }) => {
      if (status === 'readyToPlay' && !player.playing && player.currentTime < 0.5) player.play();
    });
    return () => sub.remove();
  }, [player]);
  return <VideoView player={player} nativeControls playsInline contentFit="contain" style={{ width: '100%', height: '100%' }} />;
}

/** Larger preview of one design, with the two ways to continue. */
export function TemplateScreen(props: {
  design: TemplateInfo;
  category?: Category;
  onBack: () => void;
  onType: () => void;
  onScan: () => void;
  /** Colour versions of this design (including itself); tapping one switches to it. */
  variants?: TemplateInfo[];
  onSwitch?: (t: TemplateInfo) => void;
}) {
  const t = props.design;
  useEffect(() => {
    track('design_open');
  }, [t.id]);
  const vs = props.variants ?? [];
  const cat = props.category;
  const [watching, setWatching] = useState(false);
  const includes = [
    ...(t.opening ? [`Animated start: ${t.opening}`] : []),
    ...(cat
      ? [...cat.sections.map((sec) => sec.title), `${cat.events.title}: date, time and venue`]
      : ['Names, dates and venue']),
  ];
  return (
    <SafeAreaView style={s.screen}>
      <Header title="Design" onBack={props.onBack} />
      <ScrollView contentContainerStyle={[s.column, s.scroll]}>
        <View
          style={{
            width: '62%',
            maxWidth: 260,
            alignSelf: 'center',
            aspectRatio: 9 / 16,
            borderRadius: 16,
            overflow: 'hidden',
            backgroundColor: C.line,
          }}
        >
          {watching && t.sample_video_url ? (
            <SamplePlayer uri={t.sample_video_url} />
          ) : t.preview_video_url ? (
            <PreviewVideo uri={t.preview_video_url} poster={t.preview_url} style={{ width: '100%', height: '100%' }} />
          ) : t.preview_url ? (
            <Image source={{ uri: t.preview_url }} style={{ width: '100%', height: '100%' }} />
          ) : null}
        </View>

        {t.sample_video_url ? (
          <Pressable
            accessibilityRole="button"
            onPress={() => setWatching(!watching)}
            hitSlop={6}
            style={({ pressed }) => [
              s.row,
              {
                alignSelf: 'center',
                marginTop: 14,
                paddingHorizontal: 16,
                height: 40,
                borderRadius: 20,
                backgroundColor: pressed ? C.goldSoft : C.surface,
                borderWidth: 1,
                borderColor: C.gold,
              },
            ]}
          >
            <Ionicons name={watching ? 'close' : 'play'} size={16} color={C.maroon} />
            <Text style={{ fontFamily: F.semi, fontSize: 14, color: C.maroon, marginLeft: 6 }}>
              {watching ? 'Close sample' : 'Watch full sample with music'}
            </Text>
          </Pressable>
        ) : (
          <Text style={[s.small, { textAlign: 'center', marginTop: 10 }]}>Full sample video coming soon</Text>
        )}

        {vs.length > 1 && (
          <View style={{ marginTop: 18, alignItems: 'center' }}>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center' }}>
              {vs.map((v) => {
                const on = v.id === t.id;
                return (
                  <Pressable
                    key={v.id}
                    onPress={() => !on && props.onSwitch?.(v)}
                    accessibilityRole="button"
                    accessibilityState={{ selected: on }}
                    accessibilityLabel={`${v.colour ?? 'Colour'} version, style ${v.code ?? ''}`}
                    hitSlop={6}
                    style={{ width: 34, height: 34, borderRadius: 17, margin: 5, alignItems: 'center', justifyContent: 'center',
                             borderWidth: on ? 2 : 1, borderColor: on ? C.ink : C.line }}
                  >
                    <View style={{ width: 24, height: 24, borderRadius: 12, backgroundColor: v.swatch ?? C.gold }} />
                  </Pressable>
                );
              })}
            </View>
            <Text style={[s.small, { marginTop: 2 }]}>
              {t.colour && t.colour !== 'Original' ? `${t.colour} lettering` : 'Original colours'} · {vs.length} colours
            </Text>
          </View>
        )}
        {!!t.code && <Text style={[s.small, { marginTop: vs.length > 1 ? 14 : 22, color: C.gold, letterSpacing: 0.5 }]}>Style {t.code}</Text>}
        <Text style={[s.title, { marginTop: t.code ? 2 : 22 }]}>{t.title}</Text>
        {!!t.description && <Text style={[s.muted, { marginTop: 6 }]}>{t.description}</Text>}

        <View style={{ marginTop: 18 }}>
          {includes.map((line) => (
            <View key={line} style={[s.row, { marginBottom: 8, alignItems: 'flex-start' }]}>
              <View style={{ width: 6, height: 6, borderRadius: 3, backgroundColor: C.gold, marginTop: 8, marginRight: 10 }} />
              <Text style={[s.body, { flex: 1 }]}>{line}</Text>
            </View>
          ))}
        </View>
        <Text style={[s.small, { marginTop: 6 }]}>
          Your names and dates replace the sample text. The preview is free; you pay only to download the video without the
          watermark.
        </Text>
      </ScrollView>
      <SafeAreaView edges={['bottom']} style={s.footer}>
        <View style={s.column}>
          <Button title="Type the details" icon="create-outline" onPress={props.onType} />
          <Button title="Let AI read your printed card" icon="sparkles-outline" variant="secondary" onPress={props.onScan} style={{ marginTop: 10 }} />
          <Text style={[s.small, { textAlign: 'center', marginTop: 8 }]}>
            Already have a printed card? Take a photo and our AI fills in every name, date and venue for you.
          </Text>
        </View>
      </SafeAreaView>
    </SafeAreaView>
  );
}

