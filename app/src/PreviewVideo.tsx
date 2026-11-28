import { VideoView, useVideoPlayer } from 'expo-video';
import React, { useEffect, useRef, useState } from 'react';
import { Image, Platform, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';

/**
 * A small muted looping clip, used for the design previews.
 * A list can hold 25+ of these; phones stall when they all download and play at once, so on the web a
 * clip loads only when its card comes near the screen, and plays only while the card is on screen.
 */
export function PreviewVideo(props: { uri: string; poster?: string; style?: StyleProp<ViewStyle> }) {
  const box = useRef<any>(null);
  const [onScreen, setOnScreen] = useState(Platform.OS !== 'web');
  const [loaded, setLoaded] = useState(false);
  const player = useVideoPlayer(null, (p) => {
    p.loop = true;
    p.muted = true;
  });

  // Web: watch whether the card is on screen.
  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const el = box.current as unknown as Element | null;
    if (!el || typeof IntersectionObserver === 'undefined') {
      setOnScreen(true);
      return;
    }
    const io = new IntersectionObserver(([e]) => setOnScreen(e.isIntersecting), { rootMargin: '150px 0px' });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  // Load the clip the first time it comes on screen; play on screen, pause off screen.
  useEffect(() => {
    if (!onScreen) {
      player.pause();
      return;
    }
    if (!loaded) {
      player.replace(props.uri);
      setLoaded(true);
    }
    player.play();
  }, [onScreen, loaded, player, props.uri]);

  // An early play() is ignored in browsers, so start again once the clip has loaded.
  useEffect(() => {
    const sub = player.addListener('statusChange', ({ status }) => {
      if (status === 'readyToPlay' && onScreen && !player.playing) player.play();
    });
    return () => sub.remove();
  }, [player, onScreen]);

  // The still picture sits underneath, so the box is never empty while the clip loads.
  return (
    <View ref={box} style={[{ overflow: 'hidden' }, props.style]}>
      {!!props.poster && <Image source={{ uri: props.poster }} style={StyleSheet.absoluteFill} resizeMode="cover" />}
      {loaded && (
        <VideoView player={player} style={{ width: '100%', height: '100%' }} contentFit="cover" nativeControls={false} playsInline />
      )}
    </View>
  );
}
