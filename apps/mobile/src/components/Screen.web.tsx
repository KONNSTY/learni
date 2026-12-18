import React from "react";
import { ScrollView, View, useWindowDimensions, type ViewStyle } from "react-native";
import { useTheme } from "../theme";
import { Text } from "./Text";

export function Screen({ children, scroll, style, padded = true }: { children: React.ReactNode; scroll?: boolean; style?: ViewStyle; padded?: boolean }) {
  const theme = useTheme();
  const { width } = useWindowDimensions();
  const card: ViewStyle = {
    width: "100%", maxWidth: 640, alignSelf: "center",
    padding: padded ? (width < 520 ? 18 : 34) : 0,
    backgroundColor: theme.colors.surface, borderColor: theme.colors.border,
    borderWidth: 1, borderRadius: 26, gap: 18,
  };
  const content = (
    <>
      <Text center accessibilityRole="header" style={{ fontSize: 30, letterSpacing: -1.7, color: theme.scheme === "dark" ? theme.colors.primary : "#244ED6", fontWeight: "800" }}>learni.</Text>
      <View style={[card, style]}>{children}</View>
    </>
  );
  const outer: ViewStyle = { flexGrow: 1, justifyContent: "center", padding: width < 520 ? 12 : 34, gap: 18, backgroundColor: theme.colors.bg };
  return scroll
    ? <ScrollView contentContainerStyle={outer} keyboardShouldPersistTaps="handled">{content}</ScrollView>
    : <View style={outer}>{content}</View>;
}
