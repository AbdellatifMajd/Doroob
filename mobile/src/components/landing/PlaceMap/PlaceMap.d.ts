/**
 * Types of the platform-specific PlaceMap (PlaceMap.native.jsx / PlaceMap.web.jsx),
 * so TypeScript files can import it. Metro ignores this file.
 */
import type { ForwardRefExoticComponent, ReactNode, RefAttributes } from "react";

export interface PlaceMapPlace {
  id: string | number;
  latitude: number;
  longitude: number;
}

export interface PlaceMapRegion {
  latitude: number;
  longitude: number;
  latitudeDelta: number;
  longitudeDelta: number;
}

export interface PlaceMapProps {
  places: PlaceMapPlace[];
  selected: number;
  onSelect: (index: number) => void;
  /** Defaults to central Marrakech. */
  initialRegion?: PlaceMapRegion;
  /** Native only: only pass true once location permission is granted. */
  showsUserLocation?: boolean;
  /** Native only: extra map overlays (circles…). */
  children?: ReactNode;
}

declare const PlaceMap: ForwardRefExoticComponent<PlaceMapProps & RefAttributes<unknown>>;
export default PlaceMap;
