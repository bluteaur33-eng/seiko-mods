import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, TextInput, View } from 'react-native';
import { router } from 'expo-router';
import { useAuth } from '@/auth/AuthContext';
import { getSavedUsername, getServer, setServer } from '@/api/client';
import { Button, T } from '@/components/ui';
import { colors } from '@/theme';

export default function Login() {
  const { signIn, state } = useAuth();
  const [server, setSrv] = useState('');
  const [user, setUser] = useState('');
  const [pwd, setPwd] = useState('');
  const [totp, setTotp] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    getServer().then(setSrv);
    getSavedUsername().then((u) => u && setUser(u));
  }, []);
  useEffect(() => {
    if (state === 'unlocked') router.replace('/(tabs)');
  }, [state]);

  const submit = async () => {
    setBusy(true);
    setErr(null);
    try {
      await setServer(server);
      await signIn(user.trim(), pwd, totp.trim() || undefined);
      setPwd('');
    } catch (e: any) {
      setErr(e?.message ?? 'Connexion impossible');
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.bg }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView contentContainerStyle={st.wrap} keyboardShouldPersistTaps="handled">
        <T size={26} style={{ fontWeight: '800' }}>
          Perp Copilot
        </T>
        <T muted style={{ marginBottom: 24 }}>
          Accès privé — compte administrateur unique
        </T>
        <View style={{ width: '100%' }}>
          <T muted size={12}>Serveur (HTTPS)</T>
          <TextInput style={st.input} value={server} onChangeText={setSrv} autoCapitalize="none" autoCorrect={false} placeholder="https://copilot.mondomaine.com" placeholderTextColor={colors.faint} keyboardType="url" />
          <T muted size={12}>Identifiant</T>
          <TextInput style={st.input} value={user} onChangeText={setUser} autoCapitalize="none" autoCorrect={false} textContentType="username" />
          <T muted size={12}>Mot de passe</T>
          <TextInput style={st.input} value={pwd} onChangeText={setPwd} secureTextEntry textContentType="password" />
          <T muted size={12}>Code 2FA (si activé)</T>
          <TextInput style={st.input} value={totp} onChangeText={setTotp} keyboardType="number-pad" textContentType="oneTimeCode" maxLength={8} />
          <Button title={busy ? 'Connexion…' : 'Se connecter'} onPress={submit} disabled={busy || !user || !pwd || !server} />
          {err ? <T style={{ color: colors.short, marginTop: 8 }}>{err}</T> : null}
        </View>
        <T muted size={11} style={{ marginTop: 32, textAlign: 'center' }}>
          Outil d'analyse uniquement. Aucune position n'est jamais ouverte, modifiée ou fermée par l'application.
        </T>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const st = StyleSheet.create({
  wrap: { flexGrow: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  input: { backgroundColor: colors.card, color: colors.text, borderRadius: 10, borderWidth: 1, borderColor: colors.border, padding: 12, marginTop: 4, marginBottom: 12 },
});
