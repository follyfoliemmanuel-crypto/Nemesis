# Déploiement gratuit de NEMESIS sur Cloudflare (0 FCFA, sans carte bancaire)

## Prérequis
- Un compte gratuit sur https://dash.cloudflare.com (email + mot de passe uniquement, **aucune carte bancaire requise**).

---

## 1. Connexion à Cloudflare depuis PowerShell

```powershell
cd "c:\Users\DELL\Desktop\MON ROBOT\cloud-hub"
npx wrangler login
```
*(Une page s'ouvre dans ton navigateur : clique sur **Allow**.)*

---

## 2. Création de la base de données D1 (SQLite Cloud)

```powershell
npx wrangler d1 create nemesis-db
```

Copie le `database_id` affiché dans le terminal et remplace `00000000-0000-0000-0000-000000000000` dans `cloud-hub/wrangler.toml`.

Initialise ensuite les tables en ligne :

```powershell
npm run db:init:remote
```

---

## 3. Configuration des secrets du Hub Cloud (jamais stockés dans le code)

Exécute ces commandes une par une et saisis des valeurs fortes :

```powershell
npx wrangler secret put JWT_SECRET
npx wrangler secret put AGENT_TOKEN
npx wrangler secret put HMAC_SECRET
npx wrangler secret put ADMIN_EMAIL
npx wrangler secret put ADMIN_PASSWORD
```

*(Optionnel pour l'espace IA et Activepieces :)*
```powershell
npx wrangler secret put GEMINI_API_KEY
npx wrangler secret put GROQ_API_KEY
npx wrangler secret put WEBHOOK_SECRET
```

---

## 4. Déploiement du Hub Cloud (API + Cron)

```powershell
npm run deploy
```

Note l'URL affichée, par exemple : `https://nemesis-cloud-hub.<ton-sous-domaine>.workers.dev`.

---

## 5. Déploiement de l'interface Web (Cloudflare Pages)

```powershell
cd "c:\Users\DELL\Desktop\MON ROBOT\frontend"
$env:VITE_HUB_URL="https://nemesis-cloud-hub.<ton-sous-domaine>.workers.dev"
npm run build
npx wrangler pages deploy dist --project-name nemesis-ui
```

Tu obtiens une URL HTTPS permanente (ex. `https://nemesis-ui.pages.dev`) accessible 24 h/24 depuis ton téléphone et ton PC !

*(Pense ensuite à mettre `ALLOWED_ORIGIN = "https://nemesis-ui.pages.dev"` dans `cloud-hub/wrangler.toml` puis relancer `npm run deploy` dans `cloud-hub/`.)*

---

## 6. Connecter ton Agent Windows au Hub en ligne

Ouvre `agent-windows/config.json` et mets à jour :
- `"hub_url"` : `"https://nemesis-cloud-hub.<ton-sous-domaine>.workers.dev"`
- `"agent_token"` : le même que `AGENT_TOKEN`
- `"hmac_secret"` : le même que `HMAC_SECRET`

Puis lance (ou active le démarrage automatique) :
```powershell
cd "c:\Users\DELL\Desktop\MON ROBOT\agent-windows"
powershell -ExecutionPolicy Bypass -File .\install_autostart.ps1
```
