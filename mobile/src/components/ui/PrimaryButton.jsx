
import { Pressable, Text } from "react-native";

export default function PrimaryButton({
  title,
  onPress,
  secondary = false,
}) {
  return (
    <Pressable
      onPress={onPress}
      className={`items-center rounded-xl border border-primary px-5 py-4 ${
        secondary ? "bg-transparent" : "bg-primary"
      }`}
    >
      <Text
        className={`font-semibold ${
          secondary ? "text-primary" : "text-white"
        }`}
      >
        {title}
      </Text>
    </Pressable>
  );
}
