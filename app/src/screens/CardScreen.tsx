import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import React, { useState } from 'react';
import { Image, Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button, Choice, DesignChip, Header, StepBar } from '../components';
import { notify } from '../platform/notify';
import { C, F, s } from '../theme';
import { MusicPicker } from '../MusicPicker';
import { LetteringPicker } from '../LetteringPicker';
import { OpeningPicker } from '../OpeningPicker';
import { DEFAULT_TEXT_STYLE } from '../types';
import type { AiQuality, MusicChoice, MusicTrack, TemplateInfo, TextStyle } from '../types';

export type PickedCard = { uri: string; mimeType?: string | null };

const MAX_CARDS = 4;

function RemoveButton(props: { onPress: () => void }) {
  return (
    <Pressable
      onPress={props.onPress}
      accessibilityRole="button"
      accessibilityLabel="Remove this card"
      hitSlop={8}
      style={{ position: 'absolute', top: 10, right: 10, width: 30, height: 30, borderRadius: 15, alignItems: 'center',
               justifyContent: 'center', backgroundColor: 'rgba(0,0,0,0.55)' }}
    >
      <Ionicons name="close" size={18} color="#fff" />
    </Pressable>
  );
}

export function CardScreen(props: {
  design: TemplateInfo;
  tracks: MusicTrack[];
  onBack: () => void;
  onMake: (cards: PickedCard[], quality: AiQuality, music: MusicChoice, lettering: TextStyle, opening?: string) => void;
}) {
  const [cards, setCards] = useState<PickedCard[]>([]);
  const [quality, setQuality] = useState<AiQuality>('accurate');
  const [music, setMusic] = useState<MusicChoice>({ kind: 'design' });
  const [lettering, setLettering] = useState<TextStyle>(DEFAULT_TEXT_STYLE);
  const [opening, setOpening] = useState<string | undefined>(undefined);

  async function pick(fromCamera: boolean) {
    // In a browser the file picker / camera asks by itself, so only check permissions in the app.
    const perm =
      Platform.OS === 'web'
        ? { granted: true }
        : fromCamera
          ? await ImagePicker.requestCameraPermissionsAsync()
          : await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) {
      notify('Permission needed', fromCamera ? 'Allow camera access to photograph the card.' : 'Allow photo access to choose the card.');
      return;
    }
    const room = MAX_CARDS - cards.length;
    const opts: ImagePicker.ImagePickerOptions = {
      mediaTypes: ['images'],
      quality: 0.85,
      ...(fromCamera ? {} : { allowsMultipleSelection: room > 1, selectionLimit: room }),
    };
    const res = fromCamera ? await ImagePicker.launchCameraAsync(opts) : await ImagePicker.launchImageLibraryAsync(opts);
    if (res.canceled || !res.assets?.length) return;
    const picked = res.assets.slice(0, room).map((a) => ({ uri: a.uri, mimeType: a.mimeType }));
    setCards((cur) => [...cur, ...picked].slice(0, MAX_CARDS));
  }
  const full = cards.length >= MAX_CARDS;

  return (
    <SafeAreaView style={s.screen}>
      <Header title="AI card reader" onBack={props.onBack} />
      <ScrollView contentContainerStyle={[s.column, s.scroll]}>
        <StepBar step={2} />
        <DesignChip design={props.design} />

        {cards.length === 1 ? (
          <View style={[s.panel, { padding: 8 }]}>
            <Image source={{ uri: cards[0].uri }} style={{ width: '100%', aspectRatio: 0.72, borderRadius: 8 }} resizeMode="contain" />
            <RemoveButton onPress={() => setCards([])} />
          </View>
        ) : cards.length > 1 ? (
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', marginHorizontal: -5 }}>
            {cards.map((c, i) => (
              <View key={c.uri + i} style={{ width: '50%', padding: 5 }}>
                <View style={[s.panel, { padding: 6 }]}>
                  <Image source={{ uri: c.uri }} style={{ width: '100%', aspectRatio: 0.72, borderRadius: 8 }} resizeMode="contain" />
                  <Text style={[s.small, { textAlign: 'center', marginTop: 4 }]}>Card {i + 1}</Text>
                  <RemoveButton onPress={() => setCards((cur) => cur.filter((_, k) => k !== i))} />
                </View>
              </View>
            ))}
          </View>
        ) : (
          <View
            style={{
              height: 260,
              borderRadius: 14,
              borderWidth: 1.5,
              borderStyle: 'dashed',
              borderColor: C.gold,
              backgroundColor: C.surface,
              alignItems: 'center',
              justifyContent: 'center',
              paddingHorizontal: 32,
            }}
          >
            <Ionicons name="sparkles-outline" size={40} color={C.gold} />
            <Text style={[s.body, { fontFamily: F.semi, marginTop: 10, textAlign: 'center' }]}>Photograph the printed card</Text>
            <Text style={[s.small, { textAlign: 'center', marginTop: 4 }]}>
              Our AI reads the names, dates and venues, in English or Urdu, and builds the video from them. Hold the
              phone straight above the card in good light. You can correct anything after.
            </Text>
          </View>
        )}

        {!full && (
          <View style={[s.row, { marginTop: 14 }]}>
            <Button
              title={cards.length ? 'Add a card' : 'Take photo'}
              icon={cards.length ? 'add-circle-outline' : 'camera-outline'}
              variant="secondary"
              onPress={() => pick(true)}
              style={{ flex: 1, marginRight: 10 }}
            />
            <Button title="From gallery" icon="images-outline" variant="secondary" onPress={() => pick(false)} style={{ flex: 1 }} />
          </View>
        )}
        <Text style={[s.small, { marginTop: 10 }]}>
          {cards.length > 1
            ? `${cards.length} cards: the AI reads them together and makes one video with every function.`
            : 'Separate cards for the Nikah and the Valima? Add each one (up to 4); they are read together into one video.'}
        </Text>

        <Text style={[s.section, { marginTop: 24, marginBottom: 10 }]}>How should the AI read it?</Text>
        <Choice<AiQuality>
          value={quality}
          onChange={setQuality}
          options={[
            { value: 'accurate', title: 'Most accurate', note: 'Best for Urdu, fancy fonts and busy cards. Takes a little longer.' },
            { value: 'approximate', title: 'Approximate', note: 'Faster. Fine for clear, simple cards; check the names after.' },
          ]}
        />
        <View style={{ marginTop: 26 }}>
          <MusicPicker tracks={props.tracks} designMusic={props.design.music_title} value={music} onChange={setMusic} />
        </View>
        <View style={{ marginTop: 26 }}>
          <LetteringPicker value={lettering} onChange={setLettering} />
        </View>
        <View style={{ marginTop: 26 }}>
          <OpeningPicker
            category={props.design.category ?? 'marriage'}
            designOpening={props.design.opening}
            value={opening}
            onChange={setOpening}
          />
        </View>
      </ScrollView>
      <SafeAreaView edges={['bottom']} style={s.footer}>
        <View style={s.column}>
          <Button title="Create free preview" icon="sparkles-outline" disabled={!cards.length} onPress={() => cards.length && props.onMake(cards, quality, music, lettering, opening)} />
        </View>
      </SafeAreaView>
    </SafeAreaView>
  );
}
