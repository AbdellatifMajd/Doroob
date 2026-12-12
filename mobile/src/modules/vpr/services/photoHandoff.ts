/**
 * Passes a photo picked on another screen (landing page) to the scanner,
 * without putting the image in the URL or in Redux.
 */
import { Photo } from "../types";

let pendingPhoto: Photo | null = null;

export function handOffPhoto(photo: Photo): void {
  pendingPhoto = photo;
}

export function takeHandedOffPhoto(): Photo | null {
  const photo = pendingPhoto;
  pendingPhoto = null;
  return photo;
}
