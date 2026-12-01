import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import { Image, Pressable, Text, View } from 'react-native';
import { Choice } from './components';
import { C, F, s } from './theme';
import type { TextStyle } from './types';

// samples drawn with the real fonts (Ayaan & Sara / hall / date), one per font set the worker knows
const SAMPLES = [
  require('../assets/lettering/font_0.png'),
  require('../assets/lettering/font_1.png'),
  require('../assets/lettering/font_2.png'),
  require('../assets/lettering/font_3.png'),
  require('../assets/lettering/font_4.png'),
  require('../assets/lettering/font_5.png'),
  require('../assets/lettering/font_6.png'),
];
// same order as the worker's CUSTOMER_FONT_SETS
const STYLE_NAMES = ['Royal luxury', 'Modern elegance', 'Royal traditional', 'Classic', 'Champagne', 'Mughal', 'Contemporary'];

function Tile(props: { on: boolean; label: string; onPress: () => void; children: React.ReactNode }) {
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityLabel={props.label}
      accessibilityState={{ checked: props.on }}
      onPress={props.onPress}
      style={{
        width: '48.5%',
        marginBottom: 10,
        borderRadius: 12,
        borderWidth: props.on ? 2 : 1,
        borderColor: props.on ? C.maroon : C.line,
        overflow: 'hidden',
        backgroundColor: C.surface,
      }}
    >
      {props.children}
      {props.on && (
        <View style={{ position: 'absolute', top: 6, right: 6 }}>
          <Ionicons name="checkmark-circle" size={20} color={C.maroon} />
        </View>
      )}
    </Pressable>
  );
}

/** Font style, text size and text position for the customer's video. */
export function LetteringPicker(props: { value: TextStyle; onChange: (v: TextStyle) => void }) {
  const v = props.value;
  const set = (p: Partial<TextStyle>) => props.onChange({ ...v, ...p });
  return (
    <View>
      <Text style={[s.section, { marginBottom: 4 }]}>Lettering</Text>
      <Text style={[s.small, { marginBottom: 12 }]}>Optional. The words always stay clear of the pictures.</Text>

      <Text style={[s.label, { marginBottom: 8 }]}>Font style</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between' }}>
        <Tile on={v.font === undefined} label="As designed" onPress={() => set({ font: undefined })}>
          <View style={{ aspectRatio: 480 / 170, alignItems: 'center', justifyContent: 'center', padding: 8 }}>
            <Text style={{ fontFamily: F.semi, fontSize: 15, color: C.ink }}>As designed</Text>
            <Text style={[s.small, { textAlign: 'center' }]}>The design's own fonts</Text>
          </View>
        </Tile>
        {SAMPLES.map((src, i) => (
          <Tile key={i} on={v.font === i} label={STYLE_NAMES[i]} onPress={() => set({ font: i })}>
            <Image source={src} style={{ width: '100%', aspectRatio: 480 / 170 }} resizeMode="cover" />
          </Tile>
        ))}
      </View>

      <Text style={[s.label, { marginTop: 8, marginBottom: 8 }]}>Text size</Text>
      <Choice<TextStyle['size']>
        value={v.size}
        onChange={(size) => set({ size })}
        options={[
          { value: 'smaller', title: 'Smaller' },
          { value: 'normal', title: 'Normal' },
          { value: 'larger', title: 'Larger' },
        ]}
      />

      <Text style={[s.label, { marginTop: 16, marginBottom: 8 }]}>Text position</Text>
      <Choice<TextStyle['position']>
        value={v.position}
        onChange={(position) => set({ position })}
        options={[
          { value: 'higher', title: 'Higher' },
          { value: 'auto', title: 'Auto' },
          { value: 'lower', title: 'Lower' },
        ]}
      />
    </View>
  );
}
