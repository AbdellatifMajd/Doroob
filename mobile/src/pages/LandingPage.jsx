
import { ScrollView, View } from "react-native";
import Header from "../components/landing/Header";
import HeroSection from "../components/landing/HeroSection";
import VideoPreview from "../components/landing/VideoPreview";
import MapPreview from "../components/landing/MapPreview";
import ComparisonSection from "../components/landing/ComparisonSection";
import RecommendationSection from "../components/landing/RecommendationSection";
import PhotoScannerSection from "../components/landing/PhotoScannerSection";
import Footer from "../components/landing/Footer";
import HomeSearchBar from "../components/landing/HomeSearchBar";

export default function LandingPage() {
  return (
    <ScrollView className="flex-1 bg-background">
      <Header />
      <View className="w-full max-w-3xl self-center px-5">
        <HomeSearchBar />
        <HeroSection />
        <VideoPreview />
        <MapPreview />
        <PhotoScannerSection />
        <RecommendationSection />
        <ComparisonSection />
      </View>
      <Footer />
    </ScrollView>
  );
}