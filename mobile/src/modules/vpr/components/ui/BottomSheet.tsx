import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Modal, Pressable, StyleSheet, Text, View } from "react-native";
import Animated, { SlideInDown } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

interface Props {
  visible: boolean;
  onClose: () => void;
  /** Called once the sheet is fully dismissed (iOS). */
  onDismissed?: () => void;
  title?: string;
  children: ReactNode;
}

/** Lightweight bottom sheet: a modal with a backdrop, no extra dependency. */
export function BottomSheet({ visible, onClose, onDismissed, title, children }: Props) {
  const { t } = useTranslation("vpr");
  const insets = useSafeAreaInsets();

  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      statusBarTranslucent
      onRequestClose={onClose}
      onDismiss={onDismissed}
    >
      <View className="flex-1 justify-end">
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={t("common.close")}
          onPress={onClose}
          style={StyleSheet.absoluteFill}
          className="bg-black/40"
        />
        {/* Reanimated views don't take NativeWind classes: style the inner View. */}
        <Animated.View entering={SlideInDown.duration(240)} accessibilityViewIsModal>
          <View
            className="w-full max-w-xl self-center rounded-t-3xl bg-white px-5 pt-3"
            style={{ paddingBottom: Math.max(insets.bottom, 16) + 8 }}
          >
            <View className="mb-4 h-1.5 w-10 self-center rounded-full bg-orange-100" />
            {title ? (
              <Text accessibilityRole="header" className="mb-3 text-lg font-bold text-dark">
                {title}
              </Text>
            ) : null}
            {children}
          </View>
        </Animated.View>
      </View>
    </Modal>
  );
}
