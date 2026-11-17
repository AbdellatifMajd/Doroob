
import React from "react";
import {
    Text,
    TouchableOpacity,
} from "react-native";

interface PrimaryButtonProps {
    title: string;
    onPress?: () => void;
}

export default function PrimaryButton({
                                          title,
                                          onPress,
                                      }: PrimaryButtonProps) {
    return (
        <TouchableOpacity
            onPress={onPress}
            className="w-full h-[55px] bg-[#6D3C28] rounded-[15px] justify-center items-center"
        >
            <Text className="text-white text-base font-bold">
                {title}
            </Text>
        </TouchableOpacity>
    );
}
