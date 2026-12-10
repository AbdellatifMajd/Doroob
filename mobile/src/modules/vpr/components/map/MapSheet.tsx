/**
 * Full-screen map opened from a result or from the history.
 * Reuses the app's PlaceMap; the route itself is left to the phone's maps app.
 */
import { Footprints, LocateFixed, X } from "lucide-react-native";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Modal, Platform, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import PlaceMap from "../../../../components/landing/PlaceMap/PlaceMap";
import type { PlaceMapRegion } from "../../../../components/landing/PlaceMap/PlaceMap";
import { useUserLocation } from "../../hooks/useUserLocation";
import { openWalkingDirections } from "../../services/directions";
import { formatDistance } from "../../services/format";
import { Coordinates, MapTarget } from "../../types";
import { colors } from "../theme";
import { Button } from "../ui/Button";
import { IconButton } from "../ui/IconButton";
import { MapLegend } from "./MapLegend";
import { ZoneCircle } from "./ZoneCircle";

export type { MapTarget };

interface Props {
  target: MapTarget | null;
  onClose: () => void;
}

export function MapSheet({ target, onClose }: Props) {
  return (
    <Modal visible={Boolean(target)} animationType="slide" onRequestClose={onClose}>
      {target ? <MapContent target={target} onClose={onClose} /> : null}
    </Modal>
  );
}

const METERS_PER_DEGREE = 111_000;
const PLACE_DELTA = 0.008;

function regionFor(target: MapTarget): PlaceMapRegion {
  if (target.kind === "place") {
    return { ...target.coordinates, latitudeDelta: PLACE_DELTA, longitudeDelta: PLACE_DELTA };
  }
  const delta = (target.area.radiusMeters * 3) / METERS_PER_DEGREE;
  return { ...target.area.center, latitudeDelta: delta, longitudeDelta: delta };
}

function MapContent({ target, onClose }: { target: MapTarget; onClose: () => void }) {
  const { t, i18n } = useTranslation("vpr");
  const location = useUserLocation();
  const [directionsFailed, setDirectionsFailed] = useState(false);
  const isNative = Platform.OS !== "web";
  const showsUser = isNative && location.granted;
  const places = target.kind === "place" ? [{ id: "target", ...target.coordinates }] : [];
  // Native maps only: the web map is a simple embed that can't draw circles
  const area = target.kind === "zone" ? target.area : isNative ? target.cameraArea : undefined;

  const openDirections = async (destination: Coordinates) => {
    setDirectionsFailed(!(await openWalkingDirections(destination)));
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.background }}>
      <View className="flex-row items-center gap-3 px-5 py-3">
        <Text accessibilityRole="header" numberOfLines={1} className="flex-1 text-lg font-bold text-dark">
          {target.kind === "place" ? target.title : t("map.zoneTitle")}
        </Text>
        <IconButton icon={X} label={t("map.close")} onPress={onClose} />
      </View>

      <View className="flex-1 overflow-hidden">
        <PlaceMap
          places={places}
          selected={0}
          onSelect={() => undefined}
          initialRegion={regionFor(target)}
          showsUserLocation={showsUser}
        >
          {area ? <ZoneCircle area={area} /> : null}
        </PlaceMap>
      </View>

      <View className="gap-3 border-t border-orange-100 bg-white px-5 pb-4 pt-3">
        <MapLegend kind={target.kind} showsCamera={Boolean(area)} showsUser={showsUser} />

        {target.kind === "zone" ? (
          <Text className="text-sm leading-5 text-muted">
            {t("map.zoneHint", { distance: formatDistance(target.area.radiusMeters, i18n.language) })}
          </Text>
        ) : null}

        {isNative && !location.granted ? (
          <Button
            variant="ghost"
            icon={LocateFixed}
            label={location.canAsk ? t("map.showMyLocation") : t("map.allowLocation")}
            onPress={location.canAsk ? location.request : location.openSettings}
          />
        ) : null}

        {target.kind === "place" ? (
          <View className="gap-1">
            <Button
              label={t("map.directions")}
              icon={Footprints}
              accessibilityHint={t("map.directionsHint")}
              onPress={() => void openDirections(target.coordinates)}
            />
            <Text className="text-center text-xs text-muted">
              {directionsFailed ? t("map.directionsFailed") : t("map.directionsHint")}
            </Text>
          </View>
        ) : null}

        {target.kind === "place" && target.attribution ? (
          <Text className="text-center text-[10px] text-muted">{target.attribution}</Text>
        ) : null}
      </View>
    </SafeAreaView>
  );
}
