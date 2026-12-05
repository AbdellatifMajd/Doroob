/** Picks the view of the current state. Results replace the loader on the same screen. */
import { Camera, CircleHelp, LockKeyhole, LogIn, UserPlus } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import type { ScannerActions } from "../hooks/useVprScanner";
import type { ScannerState } from "../model/scannerMachine";
import { mapTargetForMatch } from "../services/mapTarget";
import type { MapTarget } from "../types";
import type { ViewerImage } from "./PhotoComparison";
import { Button } from "./ui/Button";
import { ErrorView } from "./views/ErrorView";
import { IdleView } from "./views/IdleView";
import { MatchView } from "./views/MatchView";
import { OutcomeView } from "./views/OutcomeView";
import { PartialView } from "./views/PartialView";
import { PreviewView } from "./views/PreviewView";
import { ProcessingView } from "./views/ProcessingView";

export interface ScannerViewHandlers {
  openSource: () => void;
  addSecondPhoto: () => void;
  showMap: (target: MapTarget) => void;
  enlarge: (image: ViewerImage) => void;
  signIn: () => void;
  signUp: () => void;
  discover?: () => void;
}

interface Props {
  /** Never SELECTING_IMAGE: the screen passes the state shown behind the sheet. */
  state: ScannerState;
  actions: ScannerActions;
  handlers: ScannerViewHandlers;
}

export function ScannerStateView({ state, actions, handlers }: Props) {
  const { t } = useTranslation("vpr");

  switch (state.status) {
    case "IDLE":
    case "SELECTING_IMAGE":
      return <IdleView onAddPhoto={handlers.openSource} />;

    case "IMAGE_SELECTED":
      return (
        <PreviewView
          photo={state.photo}
          refine={state.refine}
          onSubmit={actions.submit}
          onReplace={handlers.openSource}
          onRemove={actions.removePhoto}
        />
      );

    case "PROCESSING":
      return <ProcessingView photo={state.photo} onCancel={actions.cancel} />;

    case "MATCH_FOUND": {
      const { result } = state;
      const target = mapTargetForMatch(result, t("match.unnamed"));
      return (
        <MatchView
          photo={state.photo}
          result={result}
          onSeeOnMap={target ? () => handlers.showMap(target) : undefined}
          onNewScan={handlers.openSource}
          onEnlarge={handlers.enlarge}
          onDiscover={handlers.discover}
        />
      );
    }

    case "PARTIAL_MATCH": {
      const { area } = state.result;
      return (
        <PartialView
          photo={state.photo}
          result={state.result}
          onAddPhoto={handlers.addSecondPhoto}
          onSeeArea={() => area && handlers.showMap({ kind: "zone", area })}
          onNewScan={handlers.openSource}
        />
      );
    }

    case "NO_MATCH":
      return (
        <OutcomeView
          photo={state.photo}
          photoLabel={t("preview.photoLabel")}
          icon={CircleHelp}
          tone="neutral"
          title={t("noMatch.title")}
          message={t("noMatch.message")}
          actions={<Button label={t("noMatch.tryAnother")} icon={Camera} onPress={handlers.openSource} />}
        />
      );

    case "ERROR":
      return (
        <ErrorView
          photo={state.photo}
          error={state.error}
          onRetry={actions.submit}
          onReplace={handlers.openSource}
          onOptimize={actions.retryWithSmallerImage}
        />
      );

    case "QUOTA_EXCEEDED":
      return (
        <OutcomeView
          photo={state.photo}
          photoLabel={t("preview.photoLabel")}
          icon={LockKeyhole}
          tone="neutral"
          title={t("quota.title")}
          message={t("quota.message")}
          note={t("errors.photoKept")}
          actions={
            <>
              <Button label={t("quota.signIn")} icon={LogIn} onPress={handlers.signIn} />
              <Button variant="secondary" label={t("quota.signUp")} icon={UserPlus} onPress={handlers.signUp} />
            </>
          }
        />
      );
  }
}
