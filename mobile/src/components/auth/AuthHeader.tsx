
import React from "react";
import { View, Text } from "react-native";

interface AuthHeaderProps {
    title: string;
    description: string;
    subtitle?: string;
}

export default function AuthHeader({
                                       title,
                                       description,
                                       subtitle,
                                   }: AuthHeaderProps) {
    return (
        <View className="w-full items-center mb-[30px]">
            {subtitle && (
                <Text className="text-sm text-[#8A7063] mb-[10px]">
                    {subtitle}
                </Text>
            )}

            <Text className="text-[26px] font-bold text-[#6D3C28] text-center mb-[10px]">
                {title}
            </Text>

            <Text className="text-sm text-[#8A7063] text-center leading-[21px]">
                {description}
            </Text>
        </View>
    );
}
