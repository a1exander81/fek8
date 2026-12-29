<p><img src="ui/theme/favicon.svg" width="96" height="96" alt=""></p>

# fek8

Say it out loud: **"fake it"**.

fek8 puts one person's face onto another person in photos, videos and your live webcam, and keeps reusable face sets. Everything runs on your Mac: by default it listens only on `127.0.0.1` and answers only requests addressed to it (change **Server Name** in Settings and other devices on your network can open it, with a password), never opens a public link, and sends no analytics.

> **Before you use it, read [Use it responsibly](#use-it-responsibly).** Using someone's face without their permission can be illegal and can seriously hurt them.

## Requirements

| | Minimum | Recommended |
|---|---|---|
| **Mac** | Apple silicon: M1 or later | |
| **macOS** | 14 Sonoma or later | the latest macOS |
| **Memory** | 8 GB (Fast and Fair quality) | 16 GB (Pro, Ultra, long videos) |
| **Free disk space** | 15 GB | more if you make long videos |
| **Other** | internet for the first setup and start; [Homebrew](https://brew.sh) with Apple's Command Line Tools | a webcam for Live Cam; [OBS Studio](https://obsproject.com) to use it in video calls |

Intel Macs aren't supported: the PyTorch version fek8 uses has no Intel Mac build.

**Check your Mac:**
- Open the **Apple menu › About This Mac** to see your chip, memory and macOS version.
- After downloading fek8, run `bash fek8.sh check`. It tests each requirement and says what to fix. Setup runs the same check first and stops before installing anything if the Mac can't run fek8.

Where the numbers come from:
- **Memory:** swapping a 1080p video peaks at about 3 GB of memory on Fast and Fair, 3.6 GB on Pro and 4 GB on Ultra, on top of macOS and your browser.
- **Between runs:** with 16 GB, fek8 keeps the models loaded for 5 minutes after the last use, so the next photo starts at once. On Pro that holds about 1.2 GB. Macs with less memory free them after every run.
- **Disk:** the models take 5.4 GB and the Python packages 1.7 GB.
- **Tested on:** macOS 15.5 on an M4 with 16 GB.

## Start

New to Terminal? Follow the step-by-step guide: **[How to run fek8 on your Mac](docs/run-on-mac.md)**.

Short version:

```bash
bash fek8.sh check   # does this Mac meet the requirements?
bash fek8.sh setup   # first time: Python 3.11, ffmpeg, packages
bash fek8.sh         # then open http://127.0.0.1:7880
```

## What's inside

- **Photos & Video**: click a face in the preview to swap only that person (it stays on them as the video plays), trim clips on a strip of their own frames, face enhancers, masking, and a before/after divider on every result.
- **Live Cam**: apply a face to your webcam, optionally into a virtual camera for other apps. It can also give your hair the colour and texture of the hair in the photo, and draw longer hair on you that moves when you do: chin length to very long, straight, wavy or curly, loose, layered, with a fringe, or tied in a ponytail, pigtails or braids.
- **Face Sets**: build `.fsz` face sets from several photos of one person.
- **Extras**: video tools (cut, join, frames, re-encode).
- **Settings**: output formats, codec, threads, memory.

The models live in `models/` (about 5 GB). Each missing model is downloaded once, on first start, from the address in `fek8/core.py` (`MODEL_SOURCE`). The small hair model (16 MB, Google's MediaPipe, Apache 2.0) is downloaded the first time you use a hair setting in Live Cam. Results land in `output/`.

## Use it responsibly

fek8 makes realistic fake images and video of real people. That is powerful, and it can do real harm. **By using fek8 you accept that you alone are responsible for what you make with it and what you do with it.**

### Get consent, every time

- Only use a face if **that person has clearly agreed** to it being used this way. This applies to the face you put in *and* to the people in the photo or video you change.
- Agreement to be photographed is not agreement to be faked. Ask for this specific use.
- **Never use images of children or minors.**
- If someone changes their mind, delete what you made with their face.

### The legal risks

Laws differ by country and state, and they are changing fast. Depending on where you live and who is shown, making or sharing a fake of a real person can break laws on:

- **Sexual or intimate images.** Making or sharing fake nude or sexual images of a real person without consent is a crime in many places (for example, under the US TAKE IT DOWN Act and the UK Online Safety Act). Any sexual image involving a minor, real or fake, is illegal almost everywhere.
- **Fraud and impersonation.** Using a fake face or a live fake webcam to pass as someone else, to get money, access, accounts or trust, is fraud.
- **Defamation.** Showing a real person doing or saying something they didn't can damage their reputation and lead to lawsuits.
- **Personality and publicity rights.** Using someone's likeness, especially a public figure's, in ads, products or anything commercial usually needs their permission.
- **Privacy and data protection.** Faces count as personal, and often biometric, data. In the EU and UK, GDPR applies to processing them.
- **Copyright.** The photos and videos you start from may belong to someone else.
- **Labelling rules.** Some places, such as the EU under the AI Act, require AI-generated or altered media of real people to be clearly marked as fake.
- **Election and political content.** Several places restrict deceptive synthetic media of candidates and officials.

This is not legal advice. If you are unsure whether something is allowed where you live, don't do it, or ask a lawyer.

### Other reasons to be careful

- **It hurts people.** Fakes are used for bullying, harassment, revenge and blackmail. The person shown often can't prove it isn't them.
- **You can't take it back.** Once a fake is shared, copies spread and stay online.
- **Scams.** Fake video calls and voices are a common way to trick families, workplaces and banks.
- **Trust.** Convincing fakes make it harder for everyone to believe real photos and videos.
- **Platform rules.** Most social networks, video-call apps and workplaces ban deceptive or non-consensual synthetic media and will remove your content or account.

### Good habits

- Keep fakes private unless everyone shown has agreed to them being shared.
- When you share one, **say clearly that it is altered**.
- Never use a live fake webcam to make people think they are talking to someone else.

### The models have their own licences

fek8 downloads third-party models (InsightFace, GFPGAN, CodeFormer and others). Each has its own licence, and some, including InsightFace's swap models, allow **non-commercial research use only**. Check those licences before using fek8 for anything commercial.

### No warranty

fek8 is provided "as is", without warranty of any kind. Its authors and contributors are not responsible for how anyone uses it or for anything made with it.

## Look

`ui/theme/fek8.css` and `ui/theme/fek8.js`; the brand mark is in `ui/main.py` (`BRAND_MARK`) and `ui/theme/favicon.svg`.

## Licence

AGPL-3.0 (see `LICENSE`). fek8 is built on [roop-unleashed](https://github.com/C0untFloyd/roop-unleashed), which is AGPL-3.0, so fek8 must stay under the same licence. You may use, change and share it, including commercially, as long as anyone you give it to, or who uses it over a network, can get its full source code under the same licence. The models it downloads have their own licences (see above).
