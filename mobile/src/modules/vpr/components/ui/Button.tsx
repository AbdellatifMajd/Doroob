import type { LucideIcon } from "lucide-react-native";
import { Pressable, Text } from "react-native";
import { colors } from "../theme";

type Variant = "primary" | "secondary" | "ghost";

interface Props {
  label: string;
  onPress: () => void;
  variant?: Variant;
  icon?: LucideIcon;
  accessibilityHint?: string;
}

const containerStyles: Record<Variant, string> = {
  primary: "bg-primary",
  secondary: "border border-primary bg-white",
  ghost: "bg-transparent",
};

const textStyles: Record<Variant, string> = {
  primary: "text-white",
  secondary: "text-primary",
  ghost: "text-primary",
};

export function Button({
  label,
  onPress,
  variant = "primary",
  icon: Icon,
  accessibilityHint,
}: Props) {
  const iconColor = variant === "primary" ? colors.surface : colors.primary;

  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      className={`min-h-[52px] flex-row items-center justify-center gap-2 rounded-xl px-5 active:opacity-80 ${containerStyles[variant]}`}
    >
      {Icon && <Icon size={20} color={iconColor} />}
      <Text className={`text-base font-semibold ${textStyles[variant]}`}>{label}</Text>
    </Pressable>
  );
}
