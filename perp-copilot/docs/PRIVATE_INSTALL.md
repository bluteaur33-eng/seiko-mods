# Installation privée sur votre téléphone (sans App Store / Google Play publics)

La distribution privée **ne remplace pas** la sécurité : même si quelqu'un obtenait l'app, il ne
pourrait rien voir sans votre mot de passe (+ 2FA) — l'authentification est appliquée côté serveur.

## Prérequis communs

```bash
npm install -g eas-cli
cd mobile
npm install
eas login                      # compte Expo gratuit
eas init                       # crée le projet et écrit extra.eas.projectId dans app.json (requis pour le push)
```

Dans `eas.json`, profil `private`, remplacez `EXPO_PUBLIC_API_URL` par l'URL HTTPS de votre serveur
(vous pourrez aussi la saisir sur l'écran de connexion).

## Android (le plus simple)

```bash
eas build -p android --profile private
```

EAS produit un **APK**. Ouvrez le lien de téléchargement sur le téléphone, autorisez l'installation
depuis cette source, installez. Aucune publication sur Google Play.

## iOS

Apple n'autorise l'installation hors App Store que via son programme développeur. Deux options :

1. **Ad hoc (recommandé)** — nécessite l'Apple Developer Program (99 $/an).
   ```bash
   eas device:create          # enregistre l'UDID de votre iPhone (ouvrez le lien sur l'iPhone)
   eas build -p ios --profile private
   ```
   Installez via le lien/QR code fourni par EAS. Sur iOS 16+, activez *Réglages → Confidentialité et
   sécurité → Mode développeur*. Les certificats ad hoc expirent après 1 an : relancez un build.
2. **TestFlight interne** — `eas submit -p ios` puis ajoutez-vous comme testeur *interne* dans App
   Store Connect. L'app n'est pas publiée sur l'App Store ; elle reste visible uniquement pour les
   membres de votre équipe.

Sans compte développeur payant, vous pouvez utiliser l'app en développement via
`npx expo start` + un *development build* (`eas build --profile development`), mais ce mode n'est
pas adapté à un usage quotidien.

## Notifications push

1. Après `eas init`, le `projectId` est dans `app.json`.
2. (Recommandé) Dans votre compte Expo, activez *Enhanced security for push notifications*, créez un
   access token et mettez-le dans `EXPO_ACCESS_TOKEN` côté serveur.
3. Dans l'app : bouclier en haut à droite → *Activer les notifications sur ce téléphone*.
4. iOS : les builds ad hoc/TestFlight gèrent les credentials APNs automatiquement via EAS.

Le contenu affiché sur l'écran verrouillé est générique (« Nouvelle alerte ») quand
`PUSH_DISCREET=true`. Le détail n'est chargé qu'après déverrouillage biométrique.
