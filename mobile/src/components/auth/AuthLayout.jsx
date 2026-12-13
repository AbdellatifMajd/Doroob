import React from "react";
import {
    View,
    Image,
    StatusBar,
    ScrollView,
    TouchableWithoutFeedback,
    Keyboard,
} from "react-native";


export default function AuthLayout({
                                       children,
                                       logoWidth = 130,
                                       logoHeight = 130,
                                   }) {
    return (
        <TouchableWithoutFeedback
            onPress={Keyboard.dismiss}
            accessible={false}
        >
            <View className="flex-1 bg-background">
                <StatusBar barStyle="dark-content" />

                <ScrollView
                    className="flex-1 w-full"
                    contentContainerClassName="grow items-center justify-start px-6 pt-[35px] pb-[25px]"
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
