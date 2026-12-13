import React from "react";
import {
    View,
    Text,
    TouchableOpacity,
} from "react-native";


export default function AuthFooter({
                                       message,
                                       actionText,
                                       onAction,
                                   }) {
    return (
        <>
            <View className="w-full h-px bg-gray-200 mt-[30px] mb-5" />

            <View className="flex-row justify-center items-center flex-wrap mb-[30px]">
                <Text className="text-[13px] text-gray-500">
                    {message}
                </Text>

                <TouchableOpacity onPress={onAction}>
                    <Text className="text-[13px] text-[#4b2e1e] font-bold ml-[5px]">
                        {actionText}
                    </Text>
                </TouchableOpacity>
            </View>

            <View className="flex-row justify-center items-center flex-wrap gap-2">
                <TouchableOpacity>
                    <Text className="text-[11px] text-gray-500">
                        Assistance
                    </Text>
                </TouchableOpacity>

                <Text className="text-[11px] text-gray-300">|</Text>

                <TouchableOpacity>
                    <Text className="text-[11px] text-gray-500">
                        Confidentialité
                    </Text>
                </TouchableOpacity>

                <Text className="text-[11px] text-gray-300">|</Text>

                <TouchableOpacity>
                    <Text className="text-[11px] text-gray-500">
                        Conditions
                    </Text>
                </TouchableOpacity>
            </View>
        </>
    );
}
