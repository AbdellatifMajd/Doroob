import { File, Paths } from "expo-file-system";

/**
 * Deletes a temporary photo created by the picker or the optimizer.
 * Only files inside the app cache are touched: never a file the app doesn't own.
 */
export function deleteTempFile(uri: string | undefined): void {
  if (!uri || !uri.startsWith(Paths.cache.uri)) return;

  try {
    const file = new File(uri);
    if (file.exists) file.delete();
  } catch {
    // Best effort: the OS also purges the cache.
  }
}
