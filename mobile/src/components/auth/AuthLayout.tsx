
import React from "react";
import {
    View,
    Image,
    StatusBar,
    ScrollView,
    TouchableWithoutFeedback,
    Keyboard,
} from "react-native";

import { ReactNode } from "react";

interface AuthLayoutProps {
    children: ReactNode;
    logoWidth?: number;
    logoHeight?: number;
}

export default function AuthLayout({
                                       children,
                                       logoWidth = 130,
                                       logoHeight = 130,
                                   }: AuthLayoutProps) {
    return (
        <TouchableWithoutFeedback
            onPress={Keyboard.dismiss}
            accessible={false}
        >
            <View className="flex-1 bg-[#F8ECE5]">
                <StatusBar barStyle="dark-content" />

                <ScrollView
                    className="flex-1 w-full"
                    contentContainerStyle={{
                        flexGrow: 1,
                        alignItems: "center",
                        justifyContent: "flex-start",
                        paddingHorizontal: 24,
                        paddingTop: 35,
                        paddingBottom: 25,
                    }}
                    showsVerticalScrollIndicator={false}
                    keyboardShouldPersistTaps="handled"
                >
                    <View className="w-full items-center mb-5">
                        <Image
                            source={require("../../../assets/images/logo1.webp")}
                            className="w-full"
                            style={{
                                width: logoWidth,
                                height: logoHeight,
                            }}
                            resizeMode="contain"
                        />
                    </View>

                    {children}
                </ScrollView>
            </View>
        </TouchableWithoutFeedback>
    );
}
