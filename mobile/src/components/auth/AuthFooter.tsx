
import React from "react";
import {
    View,
    Text,
    TouchableOpacity,
} from "react-native";

interface AuthFooterProps {
    message: string;
    actionText: string;
    onAction: () => void;
}

export default function AuthFooter({
                                       message,
                                       actionText,
                                       onAction,
                                   }: AuthFooterProps) {
    return (
        <>
            <View className="w-full h-px bg-[#D3D3D3] mt-[30px] mb-5" />

            <View className="flex-row justify-center items-center flex-wrap mb-[30px]">
                <Text className="text-[13px] text-[#8A7063]">
                    {message}
                </Text>

                <TouchableOpacity onPress={onAction}>
                    <Text className="text-[13px] text-[#6D3C28] font-bold ml-[5px]">
                        {actionText}
                    </Text>
                </TouchableOpacity>
            </View>

            <View className="flex-row justify-center items-center flex-wrap gap-2">
                <TouchableOpacity>
                    <Text className="text-[11px] text-[#8A7063]">
                        Assistance
                    </Text>
                </TouchableOpacity>

                <Text className="text-[11px] text-[#C4A99A]">|</Text>

                <TouchableOpacity>
                    <Text className="text-[11px] text-[#8A7063]">
                        Confidentialité
                    </Text>
                </TouchableOpacity>

                <Text className="text-[11px] text-[#C4A99A]">|</Text>

                <TouchableOpacity>
                    <Text className="text-[11px] text-[#8A7063]">
                        Conditions
                    </Text>
                </TouchableOpacity>
            </View>
        </>
    );
}
