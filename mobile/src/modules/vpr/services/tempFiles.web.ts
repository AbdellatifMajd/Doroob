/** On the web, picked and resized photos are blob URLs: release their memory. */
export function deleteTempFile(uri: string | undefined): void {
  if (uri?.startsWith("blob:")) URL.revokeObjectURL(uri);
}
