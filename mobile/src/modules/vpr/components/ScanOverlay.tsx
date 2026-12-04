/**
 * Decorative, indeterminate scan animation drawn over the photo.
 * It never suggests a progress percentage. With "reduce motion" enabled,
 * a static frame replaces the moving line.
 */
import { useEffect, useState } from "react";
import { LayoutChangeEvent, StyleSheet, View } from "react-native";
import Animated, {
  cancelAnimation,
  Easing,
  useAnimatedStyle,
  useReducedMotion,
  useSharedValue,
  withRepeat,
  withTiming,
} from "react-native-reanimated";
import { colors } from "./theme";

const SWEEP_DURATION_MS = 1900;
const LINE_HEIGHT = 3;

export function ScanOverlay() {
  const reduceMotion = useReducedMotion();
  const [height, setHeight] = useState(0);
  const progress = useSharedValue(0);

  useEffect(() => {
    if (reduceMotion) return;
    progress.value = withRepeat(
      withTiming(1, { duration: SWEEP_DURATION_MS, easing: Easing.inOut(Easing.quad) }),
      -1,
      true,
    );
    return () => cancelAnimation(progress);
  }, [progress, reduceMotion]);

  const sweepStyle = useAnimatedStyle(() => ({
    transform: [{ translateY: progress.value * Math.max(height - LINE_HEIGHT, 0) }],
  }));

  const onLayout = (event: LayoutChangeEvent) => setHeight(event.nativeEvent.layout.height);

  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill} onLayout={onLayout}>
      <View style={[StyleSheet.absoluteFill, { backgroundColor: colors.overlay }]} />
      <Corners />
      {!reduceMotion && (
        <Animated.View style={[styles.sweep, sweepStyle]}>
          <View style={styles.band} />
          <View style={styles.line} />
        </Animated.View>
      )}
    </View>
  );
}

function Corners() {
  return (
    <>
      <View style={[styles.corner, styles.topLeft]} />
      <View style={[styles.corner, styles.topRight]} />
      <View style={[styles.corner, styles.bottomLeft]} />
      <View style={[styles.corner, styles.bottomRight]} />
    </>
  );
}

const CORNER = { size: 28, inset: 16, width: 3 };

const styles = StyleSheet.create({
  sweep: { position: "absolute", left: 0, right: 0, top: -36 },
  band: { height: 36, backgroundColor: "rgba(246, 217, 189, 0.18)" },
  line: { height: LINE_HEIGHT, backgroundColor: colors.scanLine, borderRadius: 2 },
  corner: {
    position: "absolute",
    width: CORNER.size,
    height: CORNER.size,
    borderColor: colors.surface,
  },
  topLeft: {
    top: CORNER.inset,
    left: CORNER.inset,
    borderTopWidth: CORNER.width,
    borderLeftWidth: CORNER.width,
    borderTopLeftRadius: 10,
  },
  topRight: {
    top: CORNER.inset,
    right: CORNER.inset,
    borderTopWidth: CORNER.width,
    borderRightWidth: CORNER.width,
    borderTopRightRadius: 10,
  },
  bottomLeft: {
    bottom: CORNER.inset,
    left: CORNER.inset,
    borderBottomWidth: CORNER.width,
    borderLeftWidth: CORNER.width,
    borderBottomLeftRadius: 10,
  },
  bottomRight: {
    bottom: CORNER.inset,
    right: CORNER.inset,
    borderBottomWidth: CORNER.width,
    borderRightWidth: CORNER.width,
    borderBottomRightRadius: 10,
  },
});
