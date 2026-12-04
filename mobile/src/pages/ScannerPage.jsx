import { useState } from "react";
import { ScrollView, Text, StyleSheet } from "react-native";
import PhotoPicker from "../components/scanner/PhotoPicker";
import ActionButton from "../components/scanner/ActionButton";
import ScanSteps from "../components/scanner/ScanSteps";
import PositionResult from "../components/scanner/PositionResult";
import { useLocatePhoto } from "../hooks/useLocatePhoto";

export default function ScannerPage() {
  const [photoUri, setPhotoUri] = useState(null);
  const { status, result, error, locate, reset } = useLocatePhoto();

  const isLoading = status === "loading";
  const canLocate = Boolean(photoUri) && (status === "idle" || status === "error");

  function handlePick(uri) {
    reset();
    setPhotoUri(uri);
  }

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>Où suis-je ?</Text>

      <PhotoPicker photoUri={photoUri} onPick={handlePick} disabled={isLoading} />

      {canLocate && <ActionButton label="Localiser" onPress={() => locate(photoUri)} />}
      {status !== "idle" && <ScanSteps steps={result?.steps} loading={isLoading} />}
      {error && <Text style={styles.error}>{error}</Text>}
      {result && <PositionResult position={result.position} bestMatch={result.best_match} />}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 16, gap: 16 },
  title: { fontSize: 24, fontWeight: "700" },
  error: { color: "#c0392b" },
});