/** Public API of the VPR module: the two entry points use these exports only. */
export { VprScannerScreen } from "./components/VprScannerScreen";
export { PhotoSourceSheet } from "./components/PhotoSourceSheet";
export { usePhotoSource } from "./hooks/usePhotoSource";
export { handOffPhoto } from "./services/photoHandoff";
export type { Photo } from "./types";
