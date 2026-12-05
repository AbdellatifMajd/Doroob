/**
 * Single scanner screen: every state (preview, scan, results, errors) is shown
 * here, with history, map and full-screen images as overlays.
 */
import { useRouter } from "expo-router";
import type { TFunction } from "i18next";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { SafeAreaView } from "react-native-safe-area-context";
import { useAfterSheetDismiss } from "../hooks/useAfterSheetDismiss";
import { useAnnounce } from "../hooks/useAnnounce";
import { usePhotoHandoff } from "../hooks/usePhotoHandoff";
import { usePhotoSource } from "../hooks/usePhotoSource";
import { useScanHistory } from "../hooks/useScanHistory";
import { useVprScanner } from "../hooks/useVprScanner";
import { ScannerState, visibleState } from "../model/scannerMachine";
import { discoveryHref } from "../services/discovery";
import type { HistoryEntry } from "../services/historyStorage";
import { mapTargetForHistory } from "../services/mapTarget";
import type { MapTarget } from "../types";
import { HistorySheet } from "./history/HistorySheet";
import { ImageViewer } from "./ImageViewer";
import { MapSheet } from "./map/MapSheet";
import type { ViewerImage } from "./PhotoComparison";
import { PhotoSourceSheet } from "./PhotoSourceSheet";
import { ScannerHeader } from "./ScannerHeader";
import { ScannerStateView, ScannerViewHandlers } from "./ScannerStateView";
import { colors } from "./theme";

const SCANNER_ROUTE = "/scanner";

export function VprScannerScreen() {
  const { t } = useTranslation("vpr");
  const router = useRouter();
  const history = useScanHistory();
  const { state, actions } = useVprScanner({ onMatch: history.add });
  const source = usePhotoSource({
    onPicked: actions.selectPhoto,
    onOpen: actions.openSource,
    onCancel: actions.cancelSelection,
  });
  const [historyVisible, setHistoryVisible] = useState(false);
  const [mapTarget, setMapTarget] = useState<MapTarget | null>(null);
  const [viewerImage, setViewerImage] = useState<ViewerImage | null>(null);
  const afterHistoryClosed = useAfterSheetDismiss();

  usePhotoHandoff(actions.selectPhoto);
  useAnnounce(announcementFor(state, t));

  const openFromHistory = (entry: HistoryEntry) => {
    setHistoryVisible(false);
    afterHistoryClosed.schedule(() => setMapTarget(mapTargetForHistory(entry, t("history.unnamed"))));
  };

  const shown = visibleState(state);
  const discover = shown.status === "MATCH_FOUND" ? discoveryHref(shown.result.place) : null;

  const handlers: ScannerViewHandlers = {
    openSource: source.open,
    addSecondPhoto: () => {
      actions.addSecondPhoto();
      source.open();
    },
    showMap: setMapTarget,
    enlarge: setViewerImage,
    signIn: () => router.push({ pathname: "/auth/LoginPage", params: { redirect: SCANNER_ROUTE } }),
    signUp: () => router.push({ pathname: "/auth/SignupPage", params: { redirect: SCANNER_ROUTE } }),
    discover: discover ? () => router.push(discover) : undefined,
  };

  return (
    <SafeAreaView edges={["top"]} style={{ flex: 1, backgroundColor: colors.background }}>
      <ScannerHeader onOpenHistory={() => setHistoryVisible(true)} />
      <ScannerStateView state={shown} actions={actions} handlers={handlers} />

      <PhotoSourceSheet {...source.sheetProps} />
      <HistorySheet
        visible={historyVisible}
        entries={history.entries}
        onClose={() => setHistoryVisible(false)}
        onDismissed={afterHistoryClosed.flush}
        onOpen={openFromHistory}
        onDelete={history.remove}
        onClear={history.clear}
      />
      <MapSheet target={mapTarget} onClose={() => setMapTarget(null)} />
      <ImageViewer image={viewerImage} onClose={() => setViewerImage(null)} />
    </SafeAreaView>
  );
}

function announcementFor(state: ScannerState, t: TFunction<"vpr">): string | null {
  switch (state.status) {
    case "PROCESSING":
      return t("processing.title");
    case "MATCH_FOUND":
      return t("match.announce", { name: state.result.place?.name ?? t("match.unnamed") });
    case "PARTIAL_MATCH":
      return t("partial.title");
    case "NO_MATCH":
      return t("noMatch.title");
    case "ERROR":
      return t(`errors.${state.error}.title`);
    case "QUOTA_EXCEEDED":
      return t("quota.title");
    default:
      return null;
  }
}
