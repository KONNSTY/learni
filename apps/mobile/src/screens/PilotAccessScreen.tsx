import React, { useState } from "react";
import { StyleSheet, View } from "react-native";
import { Button } from "../components/Button";
import { Screen } from "../components/Screen";
import { Text } from "../components/Text";
import { refreshState, signOut } from "../state/controller";
import { useApp } from "../state/store";

export function PilotAccessScreen() {
  const english = useApp((s) => s.user?.profile.ui_language === "en");
  const [checking, setChecking] = useState(false);
  const [message, setMessage] = useState("");

  async function checkAccess() {
    setChecking(true);
    try {
      await refreshState();
      setMessage(english ? "Pro access is still pending." : "Der Pro-Zugang steht noch aus.");
    } catch {
      setMessage(english ? "Could not check your access. Try again shortly." : "Der Zugang konnte gerade nicht geprüft werden.");
    } finally {
      setChecking(false);
    }
  }

  return (
    <Screen scroll>
      <View style={styles.content}>
        <Text variant="title">{english ? "Pro access required" : "Pro-Zugang erforderlich"}</Text>
        <Text>{english
          ? "The Learni team activates Pro access for invited test accounts."
          : "Das Learni-Team schaltet Pro für eingeladene Testkonten frei."}</Text>
        <Button label={english ? "Check access" : "Freigabe prüfen"} loading={checking} onPress={() => void checkAccess()} />
        {message ? <View accessibilityLiveRegion="polite"><Text>{message}</Text></View> : null}
        <Button label={english ? "Sign out" : "Abmelden"} variant="secondary" onPress={() => void signOut()} />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  content: { alignSelf: "center", width: "100%", maxWidth: 480, gap: 16, marginVertical: "auto", paddingVertical: 24 },
});
