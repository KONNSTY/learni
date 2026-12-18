import React from "react";
import { Button } from "../components/Button";
import { Screen } from "../components/Screen";
import { Text } from "../components/Text";
import { useI18n } from "../i18n";
import { finishOnboarding } from "../state/controller";

export function PlanScreen() {
  const { locale } = useI18n();
  const de = locale === "de";
  return (
    <Screen scroll style={{ gap: 18 }}>
      <Text variant="display">{de ? "Dein Sprachstudio ist bereit" : "Your voice studio is ready"}</Text>
      <Text color="textMuted">{de ? "Wähle eine Lektion und sprich mit Learni. Gespräche brauchen aktive Credits." : "Choose a lesson and talk with Learni. Conversations use active credits."}</Text>
      <Button label={de ? "Zum Sprachstudio" : "Open voice studio"} onPress={() => void finishOnboarding()} />
    </Screen>
  );
}
