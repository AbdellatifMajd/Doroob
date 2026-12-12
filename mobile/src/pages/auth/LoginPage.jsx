import React, {useState} from "react";

import {
    View,
    Text,
    TextInput,
    TouchableOpacity,
} from "react-native";
import {Ionicons} from "@expo/vector-icons";
import {router, useLocalSearchParams} from "expo-router";
import AuthLayout from "@/components/auth/AuthLayout";
import AuthHeader from "@/components/auth/AuthHeader";
import PrimaryButton from "@/components/auth/PrimaryButton";
import SocialAuthButtons from "@/components/auth/SocialAuthButtons";
import AuthFooter from "@/components/auth/AuthFooter";
import { useDispatch } from "react-redux";
import {login} from "../../store/authSlice"

export default function LoginPage() {
    const [passwordVisible, setPasswordVisible] = useState(false);
    const dispatch = useDispatch();
      const { redirect } = useLocalSearchParams();


    const handleLogin = () => {
    dispatch(login());

    // Back to the scanner already open below: the selected photo is still there.
    if (redirect === "/scanner") {
      router.dismissTo("/scanner");
      return;
    }

    router.replace("/LandingPage");
}

    return (
        <AuthLayout>
            <AuthHeader title="Welcome Back"
                        description="Sign in to access your travel journals and guides"></AuthHeader>

            <View className="w-full">

                <View
                    className="flex-row items-center bg-white rounded-[15px] px-[15px] h-[55px] mb-[18px] border border-[#E6D4C9]">
                    <Ionicons
                        name="mail-outline"
                        size={22}
                        color="#6D3C28"
                    />

                    <TextInput
                        className="flex-1 ml-3 text-sm text-[#6D3C28]"
                        placeholder="Email address"
                        placeholderTextColor="#A08B80"
                        keyboardType="email-address"
                        autoCapitalize="none"
                    />
                </View>

                <View
                    className="flex-row items-center bg-white rounded-[15px] px-[15px] h-[55px] mb-[18px] border border-[#E6D4C9]">
                    <Ionicons
                        name="lock-closed-outline"
                        size={22}
                        color="#6D3C28"
                    />

                    <TextInput
                        className="flex-1 ml-3 text-sm text-[#6D3C28]"
                        placeholder="Password"
                        placeholderTextColor="#A08B80"
                        secureTextEntry={!passwordVisible}
                    />

                    <TouchableOpacity
                        onPress={() => setPasswordVisible(!passwordVisible)}
                    >
                        <Ionicons
                            name={
                                passwordVisible
                                    ? "eye-outline"
                                    : "eye-off-outline"
                            }
                            size={22}
                            color="#6D3C28"
                        />
                    </TouchableOpacity>
                </View>

                <View className="flex-row justify-between items-center mb-[25px]">
                    <TouchableOpacity>
                        <Text className="text-[13px] text-[#6D3C28]">
                            Stay signed in
                        </Text>
                    </TouchableOpacity>

                    <TouchableOpacity>
                        <Text className="text-[13px] text-[#6D3C28] font-semibold">
                            Forgot password?
                        </Text>
                    </TouchableOpacity>
                </View>
                <PrimaryButton title="Sign in" onPress={handleLogin}></PrimaryButton>
            </View>

            <SocialAuthButtons title="OR SIGN IN WITH"/>

            <AuthFooter message="Don't have an account?" actionText="Create an account"
                        onAction={() => router.replace({ pathname: "/auth/SignupPage", params: redirect ? { redirect } : {} })}></AuthFooter>
        </AuthLayout>
    );
}
