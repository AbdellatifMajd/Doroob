import { Image } from "expo-image";
import type { ReactNode } from "react";
import { Pressable, StyleSheet, View } from "react-native";
import { Photo } from "../types";
import { colors } from "./theme";

interface Props {
  photo: Photo;
  label: string;
  size?: "large" | "compact";
  onPress?: () => void;
  /** Drawn on top of the photo (scan animation, actions…). */
  children?: ReactNode;
}

const MIN_RATIO = 3 / 4;
const MAX_RATIO = 4 / 3;

function displayRatio({ width, height }: Photo): number {
  if (!width || !height) return MIN_RATIO;
  return Math.min(Math.max(width / height, MIN_RATIO), MAX_RATIO);
}

export function PhotoFrame({ photo, label, size = "large", onPress, children }: Props) {
  const frameStyle =
    size === "large"
      ? { aspectRatio: displayRatio(photo), maxHeight: 460 }
      : { height: 200 };

  return (
    <View className="w-full overflow-hidden rounded-3xl" style={[frameStyle, styles.frame]}>
      <Pressable
        onPress={onPress}
        disabled={!onPress}
        accessibilityRole={onPress ? "imagebutton" : "image"}
        accessibilityLabel={label}
        style={StyleSheet.absoluteFill}
      >
        <Image
          source={{ uri: photo.uri }}
          style={StyleSheet.absoluteFill}
          contentFit="cover"
          transition={150}
        />
      </Pressable>
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  frame: { backgroundColor: colors.placeholder },
});
