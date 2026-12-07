# Business Shorts: A to Z Setup (sirf phone se, free)

Roz ek video: PBS ke asli rates → AI research → Python hisaab → Urdu awaaz → animation → YouTube upload.
Channel ka naam ya watermark video me nahi hai.

## Files (repo me ye 5 + 1 honi chahiyen)
main.py, render.py, urdu.py, requirements.txt, SETUP.md  +  `.github/workflows/daily.yml`

---
## STEP 1: GitHub repo
1. github.com par account → **New repository** → naam `biz-shorts` → **Private** → Create.
2. Zip phone me extract karo (Files by Google → zip par tap → Extract).
3. Repo me **Add file → Upload files** → `main.py, render.py, urdu.py, requirements.txt` select karo → **Commit changes**.
4. **Add file → Create new file** → naam me likho: `.github/workflows/daily.yml` → `daily.yml` ka poora text paste → **Commit**.

## STEP 2: Demo test (koi key nahi chahiye)
(Demo me rates **fallback snapshot** hain, live PBS nahi. Screen par "fallback" likha aayega.)
1. **Actions** tab → "Daily Business Short" → **Run workflow** → `demo` = **true** → Run.
2. 3-5 minute baad run kholo → neeche **Artifacts → video** download. Awaaz silent hogi, animation dekh lo.
   Agar ye aa gayi, to rendering theek hai.

## STEP 3: Gemini API key (AI ke liye, free)
1. **aistudio.google.com** → Google account se login → **Get API key** → **Create API key** → copy.
2. GitHub repo → **Settings → Secrets and variables → Actions → New repository secret**
   - Name: `GEMINI_API_KEY`  Value: wo key.
Default model ab `gemini-3.5-flash-lite` hai (`main.py` me `GEMINI_MODEL`). Model ka naam Google Cloud docs me hai;
free tier me uska hona third-party guides ne bataya hai, isliye apne AI Studio me limits ek bar dekh lo.
Naam badalna ho to repo variable/secret `GEMINI_MODEL` me daalo.

⚠ Ek baat: kuch guides ke mutabiq free tier par Gemini ka **Google Search grounding** nahi milta. Aisa hua to code khud
plain call par chala jata hai (research sirf model ke andaze par hogi, `script.json` me `"grounded": false` aur
`sources` me sirf PBS link aayega). Video phir bhi bante hain; QA gate waisa hi chalta hai.

(Awaaz ke liye key nahi chahiye: edge-tts free hai.)

## STEP 4: YouTube upload ki permission (3 secrets)
Browser me **Desktop site** on rakho.
1. YouTube me channel banao. Channel ko **phone number se verify** karo (youtube.com/verify).
2. **console.cloud.google.com** → Select project → **New Project** (naam: biz-shorts).
3. Menu → **APIs & Services → Library** → "YouTube Data API v3" → **Enable**.
4. **APIs & Services → OAuth consent screen** → User type **External** → app name + apni email → Save.
   Phir **Publish app** (status **In production** karo).
   ⚠ "Testing" me rahi to refresh token 7 din me expire ho jata hai aur upload band ho jayegi.
5. **Credentials → Create credentials → OAuth client ID** → **Web application** →
   Authorized redirect URIs me ye daalo: `https://developers.google.com/oauthplayground` → Create.
   **Client ID** aur **Client secret** copy karo.
6. **developers.google.com/oauthplayground** kholo → gear icon → **Use your own OAuth credentials** → ID/secret daalo.
7. Left me "Input your own scopes" me paste karo: `https://www.googleapis.com/auth/youtube.upload`
   → **Authorize APIs** → apna YouTube wala Google account → "Google hasn't verified this app" aaye to
   **Advanced → Continue** → Allow.
8. **Exchange authorization code for tokens** → **Refresh token** copy karo.
9. GitHub secrets me 3 aur banao:
   - `YT_CLIENT_ID`  - `YT_CLIENT_SECRET`  - `YT_REFRESH_TOKEN`

## STEP 5: Pehli asli run (private)
**Actions → Run workflow** → `demo` = false, `privacy` = **private**.
Studio me video dekho: awaaz, numbers, scenes. Sab theek ho to agli run `public` (roz wali auto run public hi hoti hai).

## STEP 6: Auto mode
Roz 6:30 PM (Pakistan) ke aas paas run hogi (GitHub 10-40 minute late kar sakta hai). Time badalna ho to
`daily.yml` me `cron: "30 13 * * *"` badlo (UTC; Pakistan = UTC+5).

---
## Ye system numbers kaise banata hai
- **Rates:** code Pakistan Bureau of Statistics (PBS) ki haftawar price list live download karne ki koshish karta hai
  (doodh, cheeni, chai cup, aloo, pyaaz, tel...). Maine ye live fetch abhi tak asli internet par test **nahi** kiya.
  Jin cheezon ka rate wahan nahi (chai patti, gas, kiraya), wo "andaza" likha aata hai.
- **Fallback:** agar PBS live na mile, to `main.py` ka built-in `PBS_SNAPSHOT` use hota hai. Ye Nov 2026 ke taqreeban rates hain,
  **live ya verified current PBS rates nahi**. Screen par "fallback" likha aata hai aur description me bhi saaf likha hota hai.
- **Hisaab:** AI sirf andaze deta hai (kitne cup bikte hain, 1 litre doodh se kitne cup). Jama-tafreeq Python karta hai.
- **Awaaz = screen:** har jumla ka alag voice clip banta hai, aur screen ka number/icon usi jumle ke start par aata hai.
- **Safety (private upload):** agar PBS live rates na milen **ya** AI-QA fail ho, to video **private** upload hoti hai.
  Studio me dekh kar khud public karo.
- **Sources:** `out/script.json` me `rates` (live ya fallback), `qa_passed`, `grounded` aur `sources` (PBS link + Google Search ke links)
  save hote hain, aur description me "Sources (research)" ke neeche relevant links jate hain.

## Masle aur hal
- **Upload private dikhe:** Google ki Revision History (2 Nov 2026) ke mutabiq unverified API projects ki uploads ab
  **khud-ba-khud private nahi** hoti, aur default quota ke andar public/unlisted upload ke liye audit zaroori nahi.
  Phir bhi koi video private dikhe to uski wajah YouTube Studio ke video status me dekho aur har video ka privacy ek bar check kar lo.
  Log me `[youtube] uploaded ... requested: ... | actual: ...` likha aata hai. Upload fail ho to video run ke **Artifacts** me
  3 din rehti hai, download karke Studio se upload kar do.
- **Quota (default, Google docs):** `videos.insert` ke **100 calls/din** alag bucket me hain (har call 1 unit);
  baqi endpoints ke **10,000 units/din**; quota raat 12 baje Pacific Time par reset hota hai. Roz 1 video isse bohat kam hai.
  (Purani guides me "1,600 units per upload, roz 6 videos" likha hota hai, wo ab purani maloomat hai.)
- **Awaaz badalni:** workflow me env `TTS_VOICE: ur-PK-UzmaNeural` (female) add karo. Speed: `TTS_RATE: "+0%"`.
- **Gemini model naam error:** secret/variable `GEMINI_MODEL` me naya naam daalo.
- **Business list:** `main.py` me `BUSINESSES` list (35 built-in) me apne idea add karo.
- GitHub 60 din repo inactive ho to schedule roak sakta hai; history commit usay chalta rakhta hai, phir bhi mahine me ek bar Actions tab dekh lo.

## Monetization
- Har video me alag business, alag numbers, research aur disclaimer hota hai. Sirf roz wahi saancha dohrane se bacho: `BUSINESSES` list barhate raho.
- Haftay me 1-2 video par apni awaaz ya apna tabsira (comment pin karna bhi) add karo, ye "mass-produced" flag se door rakhta hai.
- YouTube ke thresholds (subscribers/views) alag se poore karne honge, apply se pehle official YPP page dekho.
