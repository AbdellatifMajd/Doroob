import type { LucideIcon } from "lucide-react-native";
import {
  CircleAlert,
  Clock,
  Hourglass,
  ImageOff,
  Images,
  Minimize2,
  RefreshCw,
  ServerCrash,
  WifiOff,
} from "lucide-react-native";
import { useTranslation } from "react-i18next";
import type { ScanErrorCode } from "../../model/scannerMachine";
import { Photo } from "../../types";
import { Tone } from "../theme";
import { Button } from "../ui/Button";
import { OutcomeView } from "./OutcomeView";

type ErrorAction = "retry" | "replace" | "optimize";

interface ErrorConfig {
  icon: LucideIcon;
  tone: Tone;
  actions: [ErrorAction, ...ErrorAction[]];
}

/** One adapted way out per situation; the photo is never thrown away. */
const ERROR_CONFIG: Record<ScanErrorCode, ErrorConfig> = {
  NETWORK: { icon: WifiOff, tone: "warning", actions: ["retry", "replace"] },
  TIMEOUT: { icon: Hourglass, tone: "warning", actions: ["retry", "replace"] },
  SERVICE_UNAVAILABLE: { icon: ServerCrash, tone: "warning", actions: ["retry"] },
  RATE_LIMITED: { icon: Clock, tone: "warning", actions: ["retry"] },
  IMAGE_TOO_LARGE: { icon: Minimize2, tone: "warning", actions: ["optimize", "replace"] },
  INVALID_IMAGE: { icon: ImageOff, tone: "danger", actions: ["replace"] },
  BAD_RESPONSE: { icon: CircleAlert, tone: "danger", actions: ["retry", "replace"] },
  NOT_CONFIGURED: { icon: ServerCrash, tone: "neutral", actions: ["retry"] },
  UNKNOWN: { icon: CircleAlert, tone: "danger", actions: ["retry", "replace"] },
};

const ACTION_ICONS: Record<ErrorAction, LucideIcon> = {
  retry: RefreshCw,
  replace: Images,
  optimize: Minimize2,
};

interface Props {
  photo: Photo;
  error: ScanErrorCode;
  onRetry: () => void;
  onReplace: () => void;
  onOptimize: () => void;
}

export function ErrorView({ photo, error, onRetry, onReplace, onOptimize }: Props) {
  const { t } = useTranslation("vpr");
  const config = ERROR_CONFIG[error];
  const handlers: Record<ErrorAction, () => void> = {
    retry: onRetry,
    replace: onReplace,
    optimize: onOptimize,
  };
  const keepsPhoto = config.actions[0] !== "replace";

  return (
    <OutcomeView
      photo={photo}
      photoLabel={t("preview.photoLabel")}
      icon={config.icon}
      tone={config.tone}
      title={t(`errors.${error}.title`)}
      message={t(`errors.${error}.message`)}
      note={keepsPhoto ? t("errors.photoKept") : undefined}
      actions={config.actions.map((action, index) => (
        <Button
          key={action}
          variant={index === 0 ? "primary" : "secondary"}
          label={t(`errors.${action}`)}
          icon={ACTION_ICONS[action]}
          onPress={handlers[action]}
        />
      ))}
    />
  );
}
