import { Image } from "expo-image";
import { ImageOff } from "lucide-react-native";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Pressable, StyleSheet, Text, useWindowDimensions, View, ViewStyle } from "react-native";
import { devLog } from "../devLog";
import { Photo, ReferenceImage } from "../types";
import { ImageCredit } from "./ImageCredit";
import { colors } from "./theme";

export interface ViewerImage {
  uri: string;
  label: string;
  reference?: ReferenceImage;
}

interface Props {
  photo: Photo;
  reference?: ReferenceImage;
  onEnlarge: (image: ViewerImage) => void;
}

/** Always side by side (easier to compare); squarer tiles on narrow screens keep the result in view. */
const NARROW_SCREEN_MAX_WIDTH = 360;

export function PhotoComparison({ photo, reference, onEnlarge }: Props) {
  const { t } = useTranslation("vpr");
  const { width } = useWindowDimensions();
  const tileStyle = width < NARROW_SCREEN_MAX_WIDTH ? styles.squareTile : styles.tile;
  const yours: ViewerImage = { uri: photo.uri, label: t("match.yourPhoto") };
  const match: ViewerImage | null = reference
    ? { uri: reference.url, label: t("match.reference"), reference }
    : null;

  return (
    <View className="gap-2">
      <View className="flex-row gap-3">
        <Tile image={yours} style={tileStyle} onPress={() => onEnlarge(yours)} />
        {match ? (
          <Tile image={match} style={tileStyle} onPress={() => onEnlarge(match)} />
        ) : (
          <MissingReference label={t("match.reference")} style={tileStyle} />
        )}
      </View>
      {reference ? <ImageCredit image={reference} /> : null}
    </View>
  );
}

interface TileProps {
  image: ViewerImage;
  style: ViewStyle;
  onPress: () => void;
}

function Tile({ image, style, onPress }: TileProps) {
  const { t } = useTranslation("vpr");
  const [failed, setFailed] = useState(false);

  return (
    <Pressable
      onPress={onPress}
      disabled={failed}
      accessibilityRole="imagebutton"
      accessibilityLabel={t("match.enlarge", { label: image.label })}
      className="flex-1 overflow-hidden rounded-2xl active:opacity-90"
      style={style}
    >
      {failed ? (
        <Unavailable message={t("match.imageUnavailable")} />
      ) : (
        <Image
          source={{ uri: image.uri }}
          style={StyleSheet.absoluteFill}
          contentFit="cover"
          transition={200}
          onLoad={() => {
            if (image.reference) devLog("image de référence S3 affichée");
          }}
          onError={(event) => {
            if (image.reference) devLog(`image de référence S3 non chargée : ${event.error}`);
            setFailed(true);
          }}
        />
      )}
      <TileLabel label={image.label} />
    </Pressable>
  );
}

function MissingReference({ label, style }: { label: string; style: ViewStyle }) {
  const { t } = useTranslation("vpr");
  return (
    <View className="flex-1 overflow-hidden rounded-2xl" style={style}>
      <Unavailable message={t("match.noReference")} />
      <TileLabel label={label} />
    </View>
  );
}

/** Label drawn on the photo, so both photos stay aligned whatever the text length. */
function TileLabel({ label }: { label: string }) {
  return (
    <View className="absolute bottom-2 left-2 right-2 items-start">
      <View className="rounded-full bg-black/60 px-2.5 py-1">
        <Text className="text-xs font-semibold text-white">{label}</Text>
      </View>
    </View>
  );
}

function Unavailable({ message }: { message: string }) {
  return (
    <View className="flex-1 items-center justify-center gap-2 p-3 pb-10">
      <ImageOff size={22} color={colors.muted} />
      <Text className="text-center text-xs text-muted">{message}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  tile: { aspectRatio: 3 / 4, backgroundColor: colors.placeholder },
  squareTile: { aspectRatio: 1, backgroundColor: colors.placeholder },
});
