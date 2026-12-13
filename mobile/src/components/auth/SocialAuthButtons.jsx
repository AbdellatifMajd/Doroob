import React from "react";
import { View, TouchableOpacity, Text } from "react-native";

import { Ionicons } from "@expo/vector-icons";


export default function SocialAuthButtons({ title }) {
  return (
    <View>
      <View className="flex-row items-center w-full mt-[30px] mb-[25px]">
        <View className="flex-1 h-px bg-gray-200" />

        <Text className="text-xs text-gray-500 mx-3 font-semibold">
          {title}
        </Text>

        <View className="flex-1 h-px bg-gray-200" />
      </View>
      <View className="flex-row justify-center gap-5 w-full">
        <TouchableOpacity
          className="w-14 h-14 bg-white rounded-full justify-center items-center border border-gray-200"
          onPress={() => alert("Google")}
        >
          <Ionicons name="logo-google" size={25} color="#DB4437" />
        </TouchableOpacity>

        <TouchableOpacity
          className="w-14 h-14 bg-white rounded-full justify-center items-center border border-gray-200"
          onPress={() => alert("Facebook")}
        >
          <Ionicons name="logo-facebook" size={25} color="#1877F2" />
        </TouchableOpacity>

        <TouchableOpacity
          className="w-14 h-14 bg-white rounded-full justify-center items-center border border-gray-200"
          onPress={() => alert("Apple")}
        >
          <Ionicons name="logo-apple" size={25} color="#000000" />
        </TouchableOpacity>
      </View>
    </View>
  );
}
