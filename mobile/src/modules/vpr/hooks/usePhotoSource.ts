/**
 * Source bottom sheet (camera / gallery) shared by the scanner and the landing page.
 */
import { useCallback, useState } from "react";
import { Linking } from "react-native";
import {
  pickPhoto,
  PhotoSourceKind,
  PickOutcome,
  SourceNotice,
} from "../services/pickPhoto";
import { Photo } from "../types";
import { useAfterSheetDismiss } from "./useAfterSheetDismiss";

interface Options {
  onPicked: (photo: Photo) => void;
  onOpen?: () => void;
  onCancel?: () => void;
}

export interface PhotoSourceSheetProps {
  visible: boolean;
  notice: SourceNotice | null;
  onClose: () => void;
  onDismissed: () => void;
  onCamera: () => void;
  onLibrary: () => void;
  onOpenSettings: () => void;
}

export function usePhotoSource({ onPicked, onOpen, onCancel }: Options) {
  const [visible, setVisible] = useState(false);
  const [notice, setNotice] = useState<SourceNotice | null>(null);
  const afterClose = useAfterSheetDismiss();

  const open = useCallback(() => {
    setNotice(null);
    setVisible(true);
    onOpen?.();
  }, [onOpen]);

  const close = useCallback(() => {
    setVisible(false);
    setNotice(null);
    onCancel?.();
  }, [onCancel]);

  const handleOutcome = useCallback(
    (outcome: PickOutcome) => {
      if (outcome.type === "picked") onPicked(outcome.photo);
      else if (outcome.type === "cancelled") onCancel?.();
      else {
        // Reopens the sheet with an explanation and an alternative.
        setNotice(outcome.notice);
        setVisible(true);
      }
    },
    [onPicked, onCancel],
  );

  const choose = useCallback(
    (source: PhotoSourceKind) => {
      setVisible(false);
      afterClose.schedule(() => void pickPhoto(source).then(handleOutcome));
    },
    [afterClose, handleOutcome],
  );

  const sheetProps: PhotoSourceSheetProps = {
    visible,
    notice,
    onClose: close,
    onDismissed: afterClose.flush,
    onCamera: () => choose("camera"),
    onLibrary: () => choose("library"),
    onOpenSettings: () => void Linking.openSettings(),
  };

  return { open, sheetProps };
}
