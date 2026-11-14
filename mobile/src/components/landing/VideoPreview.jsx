
import { useTranslation } from "react-i18next";
import { View, Text, Pressable } from "react-native";
import { useVideoPlayer, VideoView } from "expo-video";

export default function VideoPreview() {
  const { t } = useTranslation();

  const player = useVideoPlayer(
    require("../../../assets/videos/video_marrakech.mp4"),
    (player) => {
      player.loop = true;
      player.muted = true;
      player.play();
    }
  );

  const handleTogglePlayback = () => {
    if (player.playing) {
      player.pause();
    } else {
      player.play();
    }
  };

  return (
    <View className="mb-8 gap-3">
      <Text className="text-xs font-bold text-primary">
        {t("videoPreview.title")}
      </Text>

      <View className="h-56 overflow-hidden rounded-2xl">
        <VideoView
          player={player}
          style={{
            width: "100%",
            height: "100%",
          }}
          contentFit="cover"
          nativeControls={false}
        />

        <Pressable
          onPress={handleTogglePlayback}
          className="absolute inset-0"
        />
      </View>
    </View>
  );
}
