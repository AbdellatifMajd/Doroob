import { File } from "expo-file-system";
import { Photo } from "../types";

export async function appendPhoto(
  form: FormData,
  photo: Photo,
): Promise<void> {
  const file = new File(photo.uri);

  form.append("image", file, "photo.jpg");
}