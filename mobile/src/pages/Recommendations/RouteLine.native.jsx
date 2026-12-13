import React from "react";
import { View } from "react-native";
import { Marker, Polyline } from "react-native-maps";

/** Tracé de l'itinéraire à pied et point de départ, dessinés dans la carte (PlaceMap). */
export default function RouteLine({ coordinates }) {
  if (!coordinates?.length) return null;
  const points = coordinates.map(([latitude, longitude]) => ({ latitude, longitude }));

  return (
    <>
      <Polyline coordinates={points} strokeColor="#9A5B2B" strokeWidth={5} lineJoin="round" lineCap="round" />
      <Marker coordinate={points[0]} anchor={{ x: 0.5, y: 0.5 }} tracksViewChanges={false}>
        <View
          style={{
            width: 16,
            height: 16,
            borderRadius: 8,
            backgroundColor: "#FFFFFF",
            borderWidth: 4,
            borderColor: "#4b2e1e",
          }}
        />
      </Marker>
    </>
  );
}
