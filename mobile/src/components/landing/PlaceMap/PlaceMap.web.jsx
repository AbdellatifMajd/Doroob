import { forwardRef } from "react";

const embedUrl = ({ latitude, longitude }) =>
  `https://maps.google.com/maps?q=${latitude},${longitude}&z=16&output=embed`;

const PlaceMap = forwardRef(({ places, selected }, _ref) => {
  const place = places[selected];
  if (!place) return null;

  return (
    <iframe
      title="map"
      src={embedUrl(place)}
      style={{ border: 0, width: "100%", height: "100%" }}
      loading="lazy"
    />
  );
});

export default PlaceMap;