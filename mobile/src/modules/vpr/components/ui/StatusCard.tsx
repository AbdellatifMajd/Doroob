import type { LucideIcon } from "lucide-react-native";
import type { ReactNode } from "react";
import { Text, View } from "react-native";
import { Tone, toneColors } from "../theme";

interface Props {
  icon: LucideIcon;
  tone: Tone;
  title: string;
  message?: string;
  children?: ReactNode;
}

/** Icon + title + short explanation. The icon repeats the tone, never color alone. */
export function StatusCard({ icon: Icon, tone, title, message, children }: Props) {
  const { fg, bg } = toneColors[tone];

  return (
    <View className="gap-3 rounded-2xl border border-orange-100 bg-white p-4">
      <View className="flex-row items-center gap-3">
        <View className="h-10 w-10 items-center justify-center rounded-full" style={{ backgroundColor: bg }}>
          <Icon size={20} color={fg} />
        </View>
        <Text accessibilityRole="header" className="flex-1 text-lg font-bold text-dark">
          {title}
        </Text>
      </View>
      {message ? <Text className="text-sm leading-5 text-muted">{message}</Text> : null}
      {children}
    </View>
  );
}
