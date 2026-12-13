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
import {loginUser} from "../../services/authApi";
import {startSession} from "../../store/authSlice/session";
import {goAfterAuth} from "./afterAuth";

export default function LoginPage() {
    const [passwordVisible, setPasswordVisible] = useState(false);
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [error, setError] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const dispatch = useDispatch();
    const { redirect } = useLocalSearchParams();

    const handleLogin = async () => {
        if (isSubmitting) return;

        if (!email.trim() || !password) {
            setError("Please enter your email and password.");
            return;
        }

        setError("");
        setIsSubmitting(true);
        try {
            const session = await loginUser({ email, password });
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
            <AuthHeader title="Welcome Back"
                        description="Sign in to access your travel journals and guides"></AuthHeader>

            <View className="w-full">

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
                        onSubmitEditing={handleLogin}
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

                <View className="flex-row justify-between items-center mb-[25px]">
                    <TouchableOpacity>
                        <Text className="text-[13px] text-[#4b2e1e]">
                            Stay signed in
                        </Text>
                    </TouchableOpacity>

                    <TouchableOpacity>
                        <Text className="text-[13px] text-[#4b2e1e] font-semibold">
                            Forgot password?
                        </Text>
                    </TouchableOpacity>
                </View>
                {error ? (
                    <Text className="text-[13px] text-red-600 text-center mb-3">
                        {error}
                    </Text>
                ) : null}
                <PrimaryButton
                    title={isSubmitting ? "Signing in..." : "Sign in"}
                    onPress={handleLogin}
                    disabled={isSubmitting}
                ></PrimaryButton>
            </View>

            <SocialAuthButtons title="OR SIGN IN WITH"/>

            <AuthFooter message="Don't have an account?" actionText="Create an account"
                        onAction={() => router.replace({ pathname: "/auth/SignupPage", params: redirect ? { redirect } : {} })}></AuthFooter>
        </AuthLayout>
    );
}
