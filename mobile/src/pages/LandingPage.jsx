import { View, Text, StyleSheet } from "react-native";

function LandingPage() {
  return (
    <View style={styles.container}>
      <Text style={styles.title}>Welcome to Doroob 🌍</Text>
      <Text style={styles.subtitle}>
        Discover Marrakech, your way.
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
  },
  title: {
    fontSize: 28,
    fontWeight: "bold",
  },
  subtitle: {
    fontSize: 16,
    marginTop: 10,
  },
});

export default LandingPage;