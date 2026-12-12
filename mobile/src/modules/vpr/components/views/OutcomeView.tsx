import type { LucideIcon } from "lucide-react-native";
import type { ReactNode } from "react";
import { Text } from "react-native";
import { Photo } from "../../types";
import { PhotoFrame } from "../PhotoFrame";
import { ScreenLayout } from "../ScreenLayout";
import { Tone } from "../theme";
import { StatusCard } from "../ui/StatusCard";

interface Props {
  photo: Photo;
  photoLabel: string;
  icon: LucideIcon;
  tone: Tone;
  title: string;
  message: string;
  note?: string;
  actions: ReactNode;
}

/** Shared layout of "no match", errors and guest quota: the photo stays visible. */
export function OutcomeView({ photo, photoLabel, icon, tone, title, message, note, actions }: Props) {
  return (
    <ScreenLayout actions={actions}>
      <PhotoFrame photo={photo} label={photoLabel} size="compact" />
      <StatusCard icon={icon} tone={tone} title={title} message={message}>
        {note ? <Text className="text-xs font-semibold text-dark">{note}</Text> : null}
      </StatusCard>
    </ScreenLayout>
  );
}
