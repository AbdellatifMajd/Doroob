import { ImageManipulator, SaveFormat } from "expo-image-manipulator";
import { vprConfig } from "../config";
import { Photo, VprError } from "../types";

export type OptimizeLevel = keyof typeof vprConfig.upload;

/**
 * Downsizes and re-encodes the photo as JPEG before the upload.
 * The image is decoded within the bounds (low memory) and keeps its EXIF orientation.
 */
export async function optimizePhoto(
  photo: Photo,
  level: OptimizeLevel = "standard",
): Promise<Photo> {
  const { maxDimension, compress } = vprConfig.upload[level];

  try {
    const context = ImageManipulator.manipulate(photo.uri, {
      maxWidth: maxDimension,
      maxHeight: maxDimension,
    });
    const image = await context.renderAsync();
    const result = await image.saveAsync({ format: SaveFormat.JPEG, compress });
    return { uri: result.uri, width: result.width, height: result.height, mimeType: "image/jpeg" };
  } catch {
    throw new VprError("INVALID_IMAGE");
  }
}
