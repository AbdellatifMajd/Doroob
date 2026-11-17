
import React, { useEffect, useRef } from "react";
import {
    Animated,
    Easing,
    Dimensions,
} from "react-native";
import { useRouter } from "expo-router";

const SCREEN_HEIGHT = Dimensions.get("window").height;

function SplashPage() {
    const router = useRouter();

    const logoOpacity = useRef(new Animated.Value(0)).current;
    const logoScale = useRef(new Animated.Value(0.85)).current;
    const logoTranslate = useRef(new Animated.Value(15)).current;

    const sloganOpacity = useRef(new Animated.Value(0)).current;

    const screenTranslate = useRef(new Animated.Value(0)).current;
    const screenOpacity = useRef(new Animated.Value(1)).current;

    useEffect(() => {
        let timeout: ReturnType<typeof setTimeout>;

        Animated.parallel([
            Animated.timing(logoOpacity, {
                toValue: 1,
                duration: 1000,
                easing: Easing.out(Easing.ease),
                useNativeDriver: true,
            }),

            Animated.spring(logoScale, {
                toValue: 1,
                friction: 8,
                tension: 35,
                useNativeDriver: true,
            }),

            Animated.timing(logoTranslate, {
                toValue: 0,
                duration: 1000,
                easing: Easing.out(Easing.ease),
                useNativeDriver: true,
            }),
        ]).start(({ finished }) => {
            if (!finished) return;

            Animated.timing(sloganOpacity, {
                toValue: 1,
                duration: 500,
                useNativeDriver: true,
            }).start(({ finished }) => {
                if (!finished) return;

                timeout = setTimeout(() => {
                    Animated.parallel([
                        Animated.timing(screenTranslate, {
                            toValue: -SCREEN_HEIGHT,
                            duration: 500,
                            easing: Easing.inOut(Easing.cubic),
                            useNativeDriver: true,
                        }),

                        Animated.timing(screenOpacity, {
                            toValue: 0,
                            duration: 500,
                            useNativeDriver: true,
                        }),
                    ]).start(({ finished }) => {
                        if (finished) {
                            router.replace("/LandingPage");
                        }
                    });
                }, 500);
            });
        });

        return () => {
            clearTimeout(timeout);
            logoOpacity.stopAnimation();
            logoScale.stopAnimation();
            logoTranslate.stopAnimation();
            sloganOpacity.stopAnimation();
            screenTranslate.stopAnimation();
            screenOpacity.stopAnimation();
        };
    }, []);

    return (
        <Animated.View
            className="flex-1 bg-[#6D3C28] justify-center items-center"
            style={{
                opacity: screenOpacity,
                transform: [{ translateY: screenTranslate }],
            }}
        >
            <Animated.Image
                source={require("../../../assets/images/Logo.png")}
                resizeMode="contain"
                className="w-[220px] h-[220px]"
                style={{
                    opacity: logoOpacity,
                    transform: [
                        { scale: logoScale },
                        { translateY: logoTranslate },
                    ],
                }}
            />

            <Animated.Text
                className="text-xs text-[#E5C6A8] tracking-[1.5px] mt-[15px]"
                style={{
                    opacity: sloganOpacity,
                }}
            >
                Discover. Explore. Experience.
            </Animated.Text>
        </Animated.View>
    );
}

export default SplashPage;
