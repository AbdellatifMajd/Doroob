import { useFocusEffect } from "expo-router";
import { useCallback } from "react";
import { takeHandedOffPhoto } from "../services/photoHandoff";
import { Photo } from "../types";

/** Picks up a photo chosen on the landing page each time the scanner gets focus. */
export function usePhotoHandoff(onPhoto: (photo: Photo) => void) {
  useFocusEffect(
    useCallback(() => {
      const photo = takeHandedOffPhoto();
      if (photo) onPhoto(photo);
    }, [onPhoto]),
  );
}
