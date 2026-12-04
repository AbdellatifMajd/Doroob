import { History } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Text, View } from "react-native";
import { IconButton } from "./ui/IconButton";

interface Props {
  onOpenHistory: () => void;
}

export function ScannerHeader({ onOpenHistory }: Props) {
  const { t } = useTranslation("vpr");

  return (
    <View className="w-full max-w-xl flex-row items-center justify-between self-center px-5 pb-3 pt-2">
      <Text accessibilityRole="header" className="flex-1 pr-3 text-2xl font-bold text-dark">
        {t("header.title")}
      </Text>
      <IconButton icon={History} label={t("header.history")} onPress={onOpenHistory} />
    </View>
  );
}
