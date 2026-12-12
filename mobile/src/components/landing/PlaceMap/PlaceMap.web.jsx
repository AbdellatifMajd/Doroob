import { forwardRef } from "react";

const embedUrl = ({ latitude, longitude }) =>
  `https://maps.google.com/maps?q=${latitude},${longitude}&z=16&output=embed`;

const PlaceMap = forwardRef(({ places, selected, initialRegion }, _ref) => {
  const target = places[selected] ?? initialRegion;
  if (!target) return null;

  return (
    <iframe
      title="map"
      src={embedUrl(target)}
      style={{ border: 0, width: "100%", height: "100%" }}
      loading="lazy"
    />
  );
});

PlaceMap.displayName = "PlaceMap";

export default PlaceMap;
