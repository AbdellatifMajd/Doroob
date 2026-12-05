import { useTranslation } from "react-i18next";
import { Linking, Text } from "react-native";
import { ReferenceImage } from "../types";

const SOURCE_NAMES: Record<string, string> = {
  mapillary: "Mapillary",
  flickr: "Flickr",
};

/** Credits required by the licence of Mapillary / Flickr images. */
export function ImageCredit({ image }: { image: ReferenceImage }) {
  const { t } = useTranslation("vpr");
  const source = SOURCE_NAMES[image.source.toLowerCase()] ?? image.source;
  const owner = image.author
    ? t("credit.by", { author: image.author })
    : t("credit.contributors", { source });
  const parts = [owner, image.author ? source : null, image.license].filter(Boolean);
  const pageUrl = image.pageUrl;

  return (
    <Text className="text-xs leading-4 text-muted">
      {parts.join(" · ")}
      {pageUrl ? " · " : null}
      {pageUrl ? (
        <Text
          accessibilityRole="link"
          onPress={() => void Linking.openURL(pageUrl)}
          className="font-semibold text-primary underline"
        >
          {t("credit.viewSource")}
        </Text>
      ) : null}
    </Text>
  );
}
