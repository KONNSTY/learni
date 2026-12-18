import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React from "react";
import { Button } from "../components/Button";
import { Screen } from "../components/Screen";
import { Text } from "../components/Text";
import { useI18n } from "../i18n";
import type { RootStackParamList } from "../navigation/types";

export function PaywallScreen({ navigation }: NativeStackScreenProps<RootStackParamList, "Paywall">) {
  const de = useI18n().locale === "de";
  return <Screen scroll>
    <Text variant="display">Credits</Text>
    <Text color="textMuted">{de ? "Dein Sprachstudio verwendet aktive Credits. Der Kauf weiterer Credits ist in Learni noch nicht verfügbar." : "The voice studio uses active credits. Additional credits are not yet available to purchase in Learni."}</Text>
    <Button label={de ? "Zurück" : "Back"} onPress={() => navigation.goBack()} />
  </Screen>;
}
