import { useEffect, useState } from 'react';
import { StyleSheet, TextInput, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '@/auth/AuthContext';
import { getSavedUsername } from '@/api/client';
import { Button, T } from './ui';
import { colors } from '@/theme';

export function LockScreen() {
  const { biometricAvailable, unlockWithBiometrics, signIn, signOut } = useAuth();
  const [err, setErr] = useState<string | null>(null);
  const [pwd, setPwd] = useState('');
  const [totp, setTotp] = useState('');
  const [user, setUser] = useState('');

  useEffect(() => {
    getSavedUsername().then((u) => setUser(u ?? ''));
    if (biometricAvailable) unlockWithBiometrics().then((ok) => !ok && setErr('Déverrouillage annulé ou refusé.'));
  }, [biometricAvailable, unlockWithBiometrics]);

  return (
    <View style={[StyleSheet.absoluteFill, st.wrap]}>
      <Ionicons name="lock-closed" size={42} color={colors.accent} />
      <T size={20} style={{ fontWeight: '700', marginTop: 12 }}>
        Perp Copilot verrouillé
      </T>
      {biometricAvailable ? (
        <View style={{ width: '80%', marginTop: 24 }}>
          <Button title="Déverrouiller (Face ID / Touch ID)" onPress={() => unlockWithBiometrics().then((ok) => setErr(ok ? null : 'Échec du déverrouillage.'))} />
        </View>
      ) : (
        <View style={{ width: '80%', marginTop: 24 }}>
          <T muted size={12}>Biométrie indisponible: mot de passe requis.</T>
          <TextInput style={st.input} value={pwd} onChangeText={setPwd} secureTextEntry placeholder="Mot de passe" placeholderTextColor={colors.faint} />
          <TextInput style={st.input} value={totp} onChangeText={setTotp} keyboardType="number-pad" placeholder="Code 2FA (si activé)" placeholderTextColor={colors.faint} />
          <Button title="Déverrouiller" onPress={() => signIn(user, pwd, totp).catch((e) => setErr(e.message))} />
        </View>
      )}
      {err ? <T style={{ color: colors.short, marginTop: 12 }}>{err}</T> : null}
      <View style={{ width: '80%', marginTop: 32 }}>
        <Button title="Se déconnecter" color={colors.cardAlt} onPress={signOut} />
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  wrap: { backgroundColor: colors.bg, alignItems: 'center', justifyContent: 'center', zIndex: 100 },
  input: { backgroundColor: colors.card, color: colors.text, borderRadius: 10, borderWidth: 1, borderColor: colors.border, padding: 12, marginTop: 10 },
});
