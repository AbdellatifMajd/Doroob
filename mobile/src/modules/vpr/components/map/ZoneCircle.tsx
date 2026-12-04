import { Circle } from "react-native-maps";
import { ProbableArea } from "../../types";
import { colors } from "../theme";

/** Uncertainty area returned by the backend, never computed by the app. */
export function ZoneCircle({ area }: { area: ProbableArea }) {
  return (
    <Circle
      center={area.center}
      radius={area.radiusMeters}
      strokeColor={colors.primary}
      strokeWidth={2}
      fillColor={colors.zoneFill}
    />
  );
}
