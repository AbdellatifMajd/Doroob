import React from "react";
import { View, Text } from "react-native";


export default function AuthHeader({
                                       title,
                                       description,
                                       subtitle,
                                   }) {
    return (
        <View className="w-full items-center mb-[30px]">
            {subtitle && (
                <Text className="text-sm text-gray-500 mb-[10px]">
                    {subtitle}
                </Text>
            )}

            <Text className="text-[26px] font-extrabold text-[#4b2e1e] uppercase text-center leading-8 mb-3">
                {title}
            </Text>

            <Text className="text-sm text-gray-500 text-center leading-[22px]">
                {description}
            </Text>
        </View>
    );
}
