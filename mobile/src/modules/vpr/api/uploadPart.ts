import { Photo } from "../types";

/** React Native's FormData accepts a { uri, name, type } descriptor for files. */
export async function appendPhoto(form: FormData, photo: Photo): Promise<void> {
  const part = {
    uri: photo.uri,
    name: "photo.jpg",
    type: photo.mimeType ?? "image/jpeg",
  };
  form.append("image", part as unknown as Blob);
}
