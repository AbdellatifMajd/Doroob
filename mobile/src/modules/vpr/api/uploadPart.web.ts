import { Photo } from "../types";

/** On the web, FormData needs a real Blob. */
export async function appendPhoto(form: FormData, photo: Photo): Promise<void> {
  const blob = photo.file ?? (await (await fetch(photo.uri)).blob());
  form.append("image", blob, "photo.jpg");
}
