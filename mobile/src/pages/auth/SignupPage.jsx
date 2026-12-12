import React, {useState} from "react";

import {
    View,
    Text,
    TextInput,
    TouchableOpacity,
    Pressable,
} from "react-native";

import {Ionicons} from "@expo/vector-icons";
import {router, useLocalSearchParams} from "expo-router";
import AuthLayout from "@/components/auth/AuthLayout";
import AuthHeader from "@/components/auth/AuthHeader";
import PrimaryButton from "@/components/auth/PrimaryButton";
import SocialAuthButtons from "@/components/auth/SocialAuthButtons";
import AuthFooter from "@/components/auth/AuthFooter";

export default function SignupPage() {
    const [passwordVisible, setPasswordVisible] = useState(false);
    const [selected, setSelected] = useState(false);
    const { redirect } = useLocalSearchParams();

    return (
        <AuthLayout>
            <AuthHeader title="CREATE YOUR ACCOUNT"
                        description="Get exclusive itineraries, local secrets and simplified bookings"
                        subtitle="Join the explorers community"></AuthHeader>


            <View className="w-full">
                <View
                    className="flex-row items-center bg-white rounded-[15px] px-[15px] h-[55px] mb-[18px] border border-[#E6D4C9]">
                    <Ionicons
                        name="person-outline"
                        size={22}
                        color="#6D3C28"
                    />

                    <TextInput
                        className="flex-1 ml-3 text-sm text-[#6D3C28]"
                        placeholder="Name"
                        placeholderTextColor="#A08B80"
                        keyboardType="default"
                        autoCapitalize="none"
                    />
                </View>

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

                <Pressable
                    className="flex-row gap-2 pb-[10px]"
                    onPress={() => setSelected(!selected)}
                >
                    <Ionicons
                        name={selected ? "checkbox" : "square-outline"}
                        size={22}
                        color="#6D3C28"
                    />

                    <Text className="text-sm text-[#8A7063] mb-[10px]">
                        I accept Doroob&apos;s{" "}
                        <Text className="text-sm mb-[10px] underline text-[#6D3C28]">
                            Terms of Service
                        </Text>
                        {" "}and{" "}
                        <Text className="text-sm mb-[10px] underline text-[#6D3C28]">
                            Privacy Policy
                        </Text>
                    </Text>
                </Pressable>
                <PrimaryButton title="Create an account" onPress={() => alert("Create an account")}></PrimaryButton>

            </View>
            <SocialAuthButtons title="OR SIGN UP WITH"/>


            <AuthFooter message="Already have an account?" actionText=" Sign in"
                        onAction={() => router.replace({ pathname: "/auth/LoginPage", params: redirect ? { redirect } : {} })}></AuthFooter>
        </AuthLayout>
    );
}
