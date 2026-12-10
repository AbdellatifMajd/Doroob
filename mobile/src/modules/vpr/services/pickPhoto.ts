import * as ImagePicker from "expo-image-picker";
import { Photo } from "../types";
import { exifLocation } from "./photoLocation";

export type PhotoSourceKind = "camera" | "library";
export type SourceNotice = "CAMERA_DENIED" | "PICK_FAILED";

export type PickOutcome =
  | { type: "picked"; photo: Photo }
  | { type: "cancelled" }
  | { type: "blocked"; notice: SourceNotice };

/** Full quality here: the photo is resized once, right before the upload. */
const PICKER_OPTIONS: ImagePicker.ImagePickerOptions = {
  mediaTypes: ["images"],
  allowsEditing: false,
  allowsMultipleSelection: false,
  quality: 1,
};

export async function pickPhoto(source: PhotoSourceKind): Promise<PickOutcome> {
  try {
    if (source === "camera" && !(await ensureCameraPermission())) {
      return { type: "blocked", notice: "CAMERA_DENIED" };
    }
    return toOutcome(await launch(source), source);
  } catch {
    return { type: "blocked", notice: "PICK_FAILED" };
  }
}

/** EXIF only for gallery photos: its GPS tags say where the photo was taken. */
function launch(source: PhotoSourceKind) {
  return source === "camera"
    ? ImagePicker.launchCameraAsync({ ...PICKER_OPTIONS, exif: false })
    : ImagePicker.launchImageLibraryAsync({ ...PICKER_OPTIONS, exif: true });
}

async function ensureCameraPermission(): Promise<boolean> {
  const current = await ImagePicker.getCameraPermissionsAsync();
  if (current.granted) return true;
  if (!current.canAskAgain) return false;
  return (await ImagePicker.requestCameraPermissionsAsync()).granted;
}

function toOutcome(result: ImagePicker.ImagePickerResult, source: PhotoSourceKind): PickOutcome {
  const asset = result.canceled ? undefined : result.assets[0];
  if (!asset) return { type: "cancelled" };

  return {
    type: "picked",
    photo: {
      uri: asset.uri,
      width: asset.width,
      height: asset.height,
      mimeType: asset.mimeType ?? undefined,
      file: asset.file,
      takenAt: source === "camera" ? Date.now() : undefined,
      location: source === "library" ? exifLocation(asset.exif) : undefined,
    },
  };
}
