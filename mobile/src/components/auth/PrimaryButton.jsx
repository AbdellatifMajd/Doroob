import React from "react";
import {
    Text,
    TouchableOpacity,
} from "react-native";


export default function PrimaryButton({
                                          title,
                                          onPress,
                                          disabled = false,
                                      }) {
    return (
        <TouchableOpacity
            onPress={onPress}
            disabled={disabled}
            className={`w-full bg-[#4b2e1e] rounded-full py-4 flex-row justify-center items-center ${
                disabled ? "opacity-70" : "opacity-100"
            }`}
        >
            <Text className="text-white text-base font-bold">
                {title}
            </Text>
        </TouchableOpacity>
    );
}
