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
import {useDispatch} from "react-redux";
import {registerUser} from "../../services/authApi";
import {startSession} from "../../store/authSlice/session";
import {goAfterAuth} from "./afterAuth";

export default function SignupPage() {
    const [passwordVisible, setPasswordVisible] = useState(false);
    const [selected, setSelected] = useState(false);
    const [name, setName] = useState("");
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [error, setError] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const dispatch = useDispatch();
    const { redirect } = useLocalSearchParams();

    const handleSignup = async () => {
        if (isSubmitting) return;

        if (!name.trim() || !email.trim() || !password) {
            setError("Please fill in your name, email and password.");
            return;
        }
        if (password.length < 8) {
            setError("Your password must be at least 8 characters.");
            return;
        }
        if (!selected) {
            setError("Please accept the Terms of Service and Privacy Policy.");
            return;
        }

        setError("");
        setIsSubmitting(true);
        try {
            const session = await registerUser({ name, email, password });
            await startSession(dispatch, session);
        } catch (e) {
            setError(e.message);
            setIsSubmitting(false);
            return;
        }
        setIsSubmitting(false);

        goAfterAuth(redirect);
    };

    return (
        <AuthLayout>
            <AuthHeader title="CREATE YOUR ACCOUNT"
                        description="Get exclusive itineraries, local secrets and simplified bookings"
                        subtitle="Join the explorers community"></AuthHeader>


            <View className="w-full">
                <View
                    className="flex-row items-center bg-white rounded-2xl px-4 h-[55px] mb-4 border border-gray-200">
                    <Ionicons
                        name="person-outline"
                        size={22}
                        color="#4b2e1e"
                    />

                    <TextInput
                        className="flex-1 h-full ml-3 py-0 text-[14px] text-[#4b2e1e]"
                        textAlignVertical="center"
                        placeholder="Name"
                        placeholderTextColor="#9CA3AF"
                        keyboardType="default"
                        autoCapitalize="words"
                        autoComplete="name"
                        value={name}
                        onChangeText={setName}
                    />
                </View>

                <View
                    className="flex-row items-center bg-white rounded-2xl px-4 h-[55px] mb-4 border border-gray-200">
                    <Ionicons
                        name="mail-outline"
                        size={22}
                        color="#4b2e1e"
                    />

                    <TextInput
                        className="flex-1 h-full ml-3 py-0 text-[14px] text-[#4b2e1e]"
                        textAlignVertical="center"
                        placeholder="Email address"
                        placeholderTextColor="#9CA3AF"
                        keyboardType="email-address"
                        autoCapitalize="none"
                        autoComplete="email"
                        value={email}
                        onChangeText={setEmail}
                    />
                </View>

                <View
                    className="flex-row items-center bg-white rounded-2xl px-4 h-[55px] mb-4 border border-gray-200">
                    <Ionicons
                        name="lock-closed-outline"
                        size={22}
                        color="#4b2e1e"
                    />

                    <TextInput
                        className="flex-1 h-full ml-3 py-0 text-[14px] text-[#4b2e1e]"
                        textAlignVertical="center"
                        placeholder="Password"
                        placeholderTextColor="#9CA3AF"
                        secureTextEntry={!passwordVisible}
                        autoCapitalize="none"
                        value={password}
                        onChangeText={setPassword}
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
                            color="#4b2e1e"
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
                        color="#4b2e1e"
                    />

                    <Text className="text-sm text-gray-500 mb-[10px]">
                        I accept Doroob&apos;s{" "}
                        <Text className="text-sm mb-[10px] underline text-[#4b2e1e]">
                            Terms of Service
                        </Text>
                        {" "}and{" "}
                        <Text className="text-sm mb-[10px] underline text-[#4b2e1e]">
                            Privacy Policy
                        </Text>
                    </Text>
                </Pressable>
                {error ? (
                    <Text className="text-[13px] text-red-600 text-center mb-3">
                        {error}
                    </Text>
                ) : null}
                <PrimaryButton
                    title={isSubmitting ? "Creating your account..." : "Create an account"}
                    onPress={handleSignup}
                    disabled={isSubmitting}
                ></PrimaryButton>

            </View>
            <SocialAuthButtons title="OR SIGN UP WITH"/>


            <AuthFooter message="Already have an account?" actionText=" Sign in"
                        onAction={() => router.replace({ pathname: "/auth/LoginPage", params: redirect ? { redirect } : {} })}></AuthFooter>
        </AuthLayout>
    );
}
