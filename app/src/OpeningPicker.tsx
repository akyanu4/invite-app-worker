import React from 'react';
import { Pressable, Text, View } from 'react-native';
import { API_URL } from './api';
import { PreviewVideo } from './PreviewVideo';
import { C, F, s } from './theme';

// The animated starts the worker can make (worker/openings.py). Short previews live on the website: /openings/<id>.mp4
const WEDDING: [string, string][] = [
  ['envelope', 'Black & gold envelope'],
  ['velvetbox', 'Emerald velvet box'],
  ['haveli', 'Haveli doors'],
  ['hallcard', 'Card in a palace hall'],
  ['bismillah', 'Bismillah in gold'],
  ['curtain', 'Velvet curtains'],
  ['shutters', 'Jharokha shutters'],
  ['scroll', 'Royal scroll'],
  ['jaali', 'Jaali screen'],
  ['petals', 'Rose petals'],
  ['bluepetals', 'Blue rose petals'],
  ['lanterns', 'Lanterns'],
  ['golddust', 'Gold dust'],
];
const PARTY: [string, string][] = [
  ['giftbox', 'Gift box'],
  ['envelope', 'Black & gold envelope'],
  ['velvetbox', 'Emerald velvet box'],
  ['golddust', 'Gold dust'],
  ['petals', 'Rose petals'],
  ['curtain', 'Velvet curtains'],
  ['hallcard', 'Card in a palace hall'],
];

function Chip(props: { on: boolean; title: string; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ checked: props.on }}
      onPress={props.onPress}
      style={({ pressed }) => ({
        paddingVertical: 8,
        paddingHorizontal: 12,
        borderRadius: 18,
        marginRight: 8,
        marginBottom: 8,
        borderWidth: props.on ? 2 : 1,
        borderColor: props.on ? C.maroon : C.line,
        backgroundColor: props.on ? C.maroonSoft : pressed ? C.goldSoft : C.surface,
      })}
    >
      <Text style={{ fontFamily: props.on ? F.semi : F.body, fontSize: 14, color: props.on ? C.maroon : C.ink }}>
        {props.title}
      </Text>
    </Pressable>
  );
}

/** The animated start of the video: the design's own, another one, or none. undefined = the design's own. */
export function OpeningPicker(props: {
  category: string;
  designOpening?: string;
  value?: string;
  onChange: (v: string | undefined) => void;
}) {
  const list = props.category === 'marriage' ? WEDDING : PARTY;
  const v = props.value;
  return (
    <View>
      <Text style={[s.section, { marginBottom: 4 }]}>Opening</Text>
      <Text style={[s.small, { marginBottom: 12 }]}>
        The animation before the first card.{props.designOpening ? ` This design starts with: ${props.designOpening}.` : ''}
      </Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
        <Chip on={v === undefined} title="As designed" onPress={() => props.onChange(undefined)} />
        {list.map(([id, title]) => (
          <Chip key={id} on={v === id} title={title} onPress={() => props.onChange(id)} />
        ))}
        <Chip on={v === 'none'} title="No opening" onPress={() => props.onChange('none')} />
      </View>
      {!!v && v !== 'none' && (
        <View style={{ alignItems: 'center', marginTop: 6 }}>
          <PreviewVideo
            key={v}
            uri={`${API_URL}/openings/${v}.mp4`}
            style={{ width: 180, aspectRatio: 9 / 16, borderRadius: 12, overflow: 'hidden', backgroundColor: C.line }}
          />
          <Text style={[s.small, { marginTop: 6 }]}>Preview with sample names</Text>
        </View>
      )}
    </View>
  );
}
