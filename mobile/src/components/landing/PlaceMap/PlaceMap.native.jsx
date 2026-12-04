import { forwardRef } from "react";
import MapView, { Marker } from "react-native-maps";
import { View } from "react-native";
import { MapPin } from "lucide-react-native";

const BROWN = "#9a5b2b";
const MARRAKECH_REGION = { latitude: 31.6305, longitude: -7.993, latitudeDelta: 0.043, longitudeDelta: 0.043 };

function Pin({ active }) {
  return (
    <View style={{
      backgroundColor: active ? BROWN : "white",
      borderColor: BROWN, borderWidth: 2, borderRadius: 50,
      padding: active ? 10 : 7,
    }}>
      <MapPin size={18} color={active ? "white" : BROWN} />
    </View>
  );
}

const PlaceMap = forwardRef(({
  places,
  selected,
  onSelect,
  initialRegion = MARRAKECH_REGION,
  showsUserLocation = false,
  children,
}, ref) => (
  <MapView
    ref={ref}
    style={{ flex: 1 }}
    initialRegion={initialRegion}
    showsUserLocation={showsUserLocation}
    showsCompass={false}
    showsPointsOfInterest={false}
    toolbarEnabled={false}
    moveOnMarkerPress={false}
  >
    {places.map((place, index) => (
      <Marker
        key={place.id}
        coordinate={{ latitude: place.latitude, longitude: place.longitude }}
        onPress={() => onSelect(index)}
      >
        <Pin active={selected === index} />
      </Marker>
    ))}
    {children}
  </MapView>
));

PlaceMap.displayName = "PlaceMap";

export default PlaceMap;
