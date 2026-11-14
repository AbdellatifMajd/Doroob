
import { View, Text } from "react-native";

const comparisons = [
  {
    title: "WITHOUT DOROOB",
    color: "text-red-500",
    symbol: "✕",
    items: [
      "3 hours lost navigating tiny souks",
      "Wandering in maze alleys",
      "Disorganized screenshots",
      "Tourist traps and outdated blogs",
    ],
  },
  {
    title: "WITH DOROOB",
    color: "text-primary",
    symbol: "✓",
    items: [
      "Guaranteed fair prices",
      "Smooth offline routes",
      "Magic photo scanner",
      "100% verified addresses",
    ],
  },
];

export default function ComparisonSection() {
  return (
    <View className="mb-10 gap-4">
      <Text className="text-center text-xs text-primary">
        WHY DOROOB?
      </Text>
      <Text className="text-center text-2xl font-bold">
        Two ways to experience Marrakech
      </Text>

      {comparisons.map((section) => (
        <View
          key={section.title}
          className="gap-3 rounded-2xl border border-orange-200 bg-white p-5"
        >
          <Text className={`font-bold ${section.color}`}>
            {section.title}
          </Text>

          {section.items.map((item) => (
            <Text key={item} className="text-sm text-dark">
              <Text className={section.color}>
                {section.symbol}{" "}
              </Text>
              {item}
            </Text>
          ))}
        </View>
      ))}
    </View>
  );
}
