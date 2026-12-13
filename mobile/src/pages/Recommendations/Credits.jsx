import React from "react";
import { Alert, Linking, Text, TouchableOpacity } from "react-native";
import { Ionicons } from "@expo/vector-icons";

// Les licences des contenus affichés (photos Commons CC BY / CC BY-SA, données OpenStreetMap ODbL,
// textes Wikipedia et Wikivoyage CC BY-SA) exigent un crédit. Il reste accessible d'un geste,
// sans encombrer l'écran : bouton ⓘ sur les photos, lien « Sources » en bas des écrans.

export const DEFAULT_SOURCES =
  "Place data © OpenStreetMap contributors (ODbL). Texts: Wikipedia and Wikivoyage (CC BY-SA). " +
  "Photos: Wikimedia Commons, author and license shown on each photo.";

/** Petit bouton ⓘ posé sur une photo : affiche l'auteur et la licence. */
export function PhotoCreditButton({ photo, style }) {
  if (!photo || (!photo.author && !photo.license)) return null;

  const showCredit = () => {
    const lines = [photo.author && `Author: ${photo.author}`, photo.license && `License: ${photo.license}`];
    const buttons = [{ text: "OK" }];
    if (photo.page_url) {
      buttons.unshift({ text: "View source", onPress: () => Linking.openURL(photo.page_url) });
    }
    Alert.alert("Photo credit", lines.filter(Boolean).join("\n"), buttons);
  };

  return (
    <TouchableOpacity
      onPress={showCredit}
      hitSlop={10}
      accessibilityLabel="Photo credit"
      style={[
        {
          position: "absolute",
          bottom: 8,
          right: 8,
          width: 22,
          height: 22,
          borderRadius: 11,
          backgroundColor: "rgba(0,0,0,0.45)",
          alignItems: "center",
          justifyContent: "center",
        },
        style,
      ]}
    >
      <Ionicons name="information" size={14} color="#FFFFFF" />
    </TouchableOpacity>
  );
}

/** Lien discret « Sources » : affiche les crédits des données et des textes. */
export function SourcesLink({ text = DEFAULT_SOURCES, className = "" }) {
  return (
    <TouchableOpacity
      onPress={() => Alert.alert("Sources", text)}
      hitSlop={8}
      className={`self-center flex-row items-center py-1 ${className}`}
      accessibilityLabel="Sources and credits"
    >
      <Ionicons name="information-circle-outline" size={12} color="#9CA3AF" />
      <Text className="text-[10px] text-gray-400 ml-1">Sources</Text>
    </TouchableOpacity>
  );
}
