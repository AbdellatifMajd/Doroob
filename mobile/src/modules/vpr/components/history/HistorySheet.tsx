import { MapPin, Trash2 } from "lucide-react-native";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { FlatList, Pressable, Text, View } from "react-native";
import { formatDistance, formatScanDate } from "../../services/format";
import type { HistoryEntry } from "../../services/historyStorage";
import { colors, confidenceTone, toneColors } from "../theme";
import { BottomSheet } from "../ui/BottomSheet";
import { Button } from "../ui/Button";
import { IconButton } from "../ui/IconButton";

interface Props {
  visible: boolean;
  entries: HistoryEntry[];
  onClose: () => void;
  onDismissed: () => void;
  onOpen: (entry: HistoryEntry) => void;
  onDelete: (id: string) => void;
  onClear: () => void;
}

export function HistorySheet({ visible, entries, onClose, onDismissed, onOpen, onDelete, onClear }: Props) {
  const { t } = useTranslation("vpr");

  return (
    <BottomSheet visible={visible} onClose={onClose} onDismissed={onDismissed} title={t("history.title")}>
      <Text className="mb-3 text-xs leading-4 text-muted">{t("history.privacy")}</Text>

      {entries.length ? (
        <FlatList
          data={entries}
          keyExtractor={(entry) => entry.id}
          style={{ maxHeight: 380 }}
          ItemSeparatorComponent={() => <View className="h-px bg-orange-100" />}
          renderItem={({ item }) => (
            <HistoryRow entry={item} onOpen={() => onOpen(item)} onDelete={() => onDelete(item.id)} />
          )}
        />
      ) : (
        <View className="items-center gap-2 py-8">
          <MapPin size={26} color={colors.muted} />
          <Text className="text-center text-sm text-muted">{t("history.empty")}</Text>
        </View>
      )}

      {entries.length ? <ClearHistory onClear={onClear} /> : null}
      <Button variant="ghost" label={t("history.close")} onPress={onClose} />
    </BottomSheet>
  );
}

interface RowProps {
  entry: HistoryEntry;
  onOpen: () => void;
  onDelete: () => void;
}

function HistoryRow({ entry, onOpen, onDelete }: RowProps) {
  const { t, i18n } = useTranslation("vpr");
  const name = entry.name ?? t("history.unnamed");
  const category = entry.category
    ? t(`category.${entry.category}`, { defaultValue: entry.category })
    : undefined;
  const area = entry.radiusMeters
    ? t("history.area", { distance: formatDistance(entry.radiusMeters, i18n.language) })
    : undefined;
  const details = [category, area, formatScanDate(entry.scannedAt, i18n.language)]
    .filter(Boolean)
    .join(" · ");
  const tone = toneColors[confidenceTone[entry.confidence]];

  return (
    <View className="flex-row items-center gap-2 py-2">
      <Pressable
        onPress={onOpen}
        accessibilityRole="button"
        accessibilityLabel={t("history.open", { name })}
        className="min-h-[52px] flex-1 flex-row items-center gap-3 rounded-xl active:bg-orange-50"
      >
        <View className="h-10 w-10 items-center justify-center rounded-full bg-orange-50">
          <MapPin size={18} color={colors.primary} />
        </View>
        <View className="flex-1 gap-0.5">
          <Text numberOfLines={1} className="text-base font-semibold text-dark">{name}</Text>
          <Text numberOfLines={1} className="text-xs text-muted">{details}</Text>
          <Text className="text-xs font-semibold" style={{ color: tone.fg }}>
            {t(`confidence.${entry.confidence}.label`)}
          </Text>
        </View>
      </Pressable>
      <IconButton icon={Trash2} label={t("history.delete", { name })} onPress={onDelete} />
    </View>
  );
}

function ClearHistory({ onClear }: { onClear: () => void }) {
  const { t } = useTranslation("vpr");
  const [confirming, setConfirming] = useState(false);

  if (!confirming) {
    return <Button variant="ghost" icon={Trash2} label={t("history.clear")} onPress={() => setConfirming(true)} />;
  }

  return (
    <View className="mt-2 gap-2 rounded-2xl bg-orange-50 p-3">
      <Text className="text-center text-sm font-semibold text-dark">{t("history.confirmClear")}</Text>
      <View className="flex-row gap-2">
        <View className="flex-1">
          <Button variant="secondary" label={t("history.cancel")} onPress={() => setConfirming(false)} />
        </View>
        <View className="flex-1">
          <Button
            label={t("history.confirm")}
            onPress={() => {
              onClear();
              setConfirming(false);
            }}
          />
        </View>
      </View>
    </View>
  );
}
