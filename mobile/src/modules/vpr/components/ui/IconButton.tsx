import type { LucideIcon } from "lucide-react-native";
import { Pressable } from "react-native";
import { colors } from "../theme";

interface Props {
  icon: LucideIcon;
  label: string;
  onPress: () => void;
  /** "overlay" sits on top of a photo. */
  variant?: "plain" | "overlay";
}

/** 44×44 touch target, labelled for screen readers. */
export function IconButton({ icon: Icon, label, onPress, variant = "plain" }: Props) {
  const isOverlay = variant === "overlay";

  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      hitSlop={6}
      className={`h-11 w-11 items-center justify-center rounded-full active:opacity-70 ${
        isOverlay ? "bg-black/55" : "border border-orange-100 bg-white"
      }`}
    >
      <Icon size={20} color={isOverlay ? colors.surface : colors.dark} />
    </Pressable>
  );
}
