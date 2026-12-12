import type { ReactNode } from "react";
import { ScrollView, View } from "react-native";

interface Props {
  children: ReactNode;
  /** Main actions, pinned at the bottom so they stay reachable with one thumb. */
  actions?: ReactNode;
}

export function ScreenLayout({ children, actions }: Props) {
  return (
    <View className="flex-1">
      <ScrollView
        className="flex-1"
        contentContainerStyle={{ flexGrow: 1, paddingHorizontal: 20, paddingBottom: 24 }}
        showsVerticalScrollIndicator={false}
      >
        <View className="w-full max-w-xl flex-1 gap-5 self-center">{children}</View>
      </ScrollView>
      {actions ? (
        <View className="border-t border-orange-100 bg-background px-5 pb-4 pt-3">
          <View className="w-full max-w-xl gap-2 self-center">{actions}</View>
        </View>
      ) : null}
    </View>
  );
}
