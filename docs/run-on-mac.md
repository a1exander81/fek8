# How to run fek8 on your Mac

This guide takes you from nothing to fek8 running in your browser. You don't need to know how to code. You will type a few commands into **Terminal**, the Mac app for typing commands.

The first time takes about **20–40 minutes**, mostly waiting for downloads. After that, starting fek8 takes seconds.

> Please read **[Use it responsibly](../README.md#use-it-responsibly)** first. Only use faces of people who have agreed to it.

## What you need

- **A Mac with Apple silicon:** M1, M2, M3, M4 or later. Intel Macs aren't supported.
- **macOS 14 Sonoma or later.**
- **At least 8 GB of memory.** 8 GB is fine for the **Fast** and **Fair** quality. For **Pro**, **Ultra** and long videos, 16 GB is recommended.
- **About 15 GB of free disk space:** about 5.4 GB for the models, 1.4 GB for Python packages, and room for your results.
- An internet connection the first time you start fek8 **and** the first time you add a face. After that, fek8 works offline.

**Not sure what your Mac has?** Open the **Apple menu** (top-left corner of the screen) and choose **About This Mac**. **Chip** shows Apple M1, M2 and so on (Intel Macs show **Processor**), plus **Memory** and the **macOS** version. For free space, open **System Settings › General › Storage**.

After step 3 you can also let fek8 check for you; see [Check your Mac](#check-your-mac).

## How to type a command

1. Click the command in this guide and copy it (**⌘ Command + C**).
2. Click in the Terminal window and paste it (**⌘ Command + V**).
3. Press **Return**.
4. Wait until the text stops scrolling and you see a line ending in `%` again. That means it's finished.

If Terminal asks for your **password**, type your Mac login password and press Return. Nothing appears as you type. That's normal.

---

## Step 1: Open Terminal

Press **⌘ Command + Space**, type `Terminal`, and press **Return**. A window with a blinking cursor opens.

## Step 2: Install Homebrew (once)

Homebrew installs the tools fek8 needs: Python and ffmpeg. If you already have it, skip to step 3. To check, run `brew --version`; if you see a version number, you have it.

Paste this and press Return:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

- It will ask for your password and to press Return to continue.
- It may install Apple's **Command Line Tools**. Let it. This can take 10 minutes.
- **Important:** when it finishes, it prints **"Next steps"** with two or three commands. **Copy and run those commands too.** Without them, your Mac won't find `brew`.

Check that it worked:

```bash
brew --version
```

You should see something like `Homebrew 4.x.x`.

## Step 3: Download fek8

Choose **one** of these.

**A. With git (easiest to update later):**

```bash
cd ~ && git clone https://github.com/a1exander81/fek8.git && cd fek8
```

**B. As a ZIP file:**

1. Open https://github.com/a1exander81/fek8, click the green **Code** button, then **Download ZIP**.
2. Double-click the ZIP in your Downloads folder to unzip it (Safari may already have done this). You get a folder called `fek8-main`.
3. In Terminal, run:

```bash
cd ~/Downloads/fek8-main
```

To check you're in the right place, run `ls`. You should see `fek8.sh` and `README.md` in the list.

### Check your Mac

```bash
bash fek8.sh check
```

fek8 checks each requirement and prints one line for each:
- **✓** means that part is fine.
- **!** is a note or something setup still needs, like Homebrew.
- **✗** means this Mac can't run fek8 until you fix that item. The line says how.

The last line sums it up: **This Mac is ready for fek8**, **This Mac can run fek8**, or **This Mac can't run fek8 yet**.

## Step 4: Set up fek8 (once)

```bash
bash fek8.sh setup
```

This first checks your Mac (the same check as above), then installs Python 3.11, ffmpeg and fek8's packages. It takes 5–15 minutes. If the check finds a **✗**, setup stops before installing anything. When it's done, you'll see:

```
fek8 is set up. Start it with: ./fek8.sh
```

## Step 5: Start fek8

```bash
bash fek8.sh
```

- **The first start downloads the models (about 5 GB).** You'll see progress bars. Let it finish, as this only happens once.
- When it's ready, your browser opens fek8 by itself. If it doesn't, open **http://127.0.0.1:7880** yourself.
- The first time you add a face, fek8 downloads one more model (face detection, about 300 MB), so stay online until that's done too. Until it finishes, no faces are found.
- **Keep the Terminal window open** while you use fek8. Closing it stops fek8.

With the default settings, fek8 is only reachable from your own Mac: nobody else on your network or the internet can open it, and websites you visit can't use it either. Leave **Server Name** in the Settings tab empty to keep it that way.

If you set it to `0.0.0.0`, the next start lets other devices on your network open fek8, and it asks for a password. Terminal shows it when fek8 starts (user `fek8`), and it changes every start. To keep one password, add a line like `server_password: pick-a-long-one` to `config.yaml` in the fek8 folder.

## Step 6: Make your first result

1. Open the **Photos & Video** tab.
2. Under **Your face**, add a clear photo of the face you want to use (with that person's permission).
3. Under **Target**, add the photo or video you want to change (with permission from the people in it).
4. Click **Start swap**.
5. When it's done, compare before and after with the divider. Click **Open output folder** to find the file. Results are saved in the `output` folder inside fek8.

> **Keep results you care about safe.** If you turn on **Clear output folder before each run** in Settings, the `output` folder is emptied every time you click **Start swap**, even if that run then fails. Copy results somewhere else first, or leave that setting off (it's off by default).

## Stop fek8

Click the Terminal window and press **Control + C**. Then you can close Terminal.

## Start it again another day

Open Terminal and run:

```bash
cd ~/fek8 && bash fek8.sh
```

If you used the ZIP, run `cd ~/Downloads/fek8-main && bash fek8.sh` instead.

## Update to the newest version

If you used git:

```bash
cd ~/fek8 && git pull && bash fek8.sh setup
```

If you used the ZIP:

1. Stop fek8, then rename your current copy so the new one can take its name:

   ```bash
   mv ~/Downloads/fek8-main ~/Downloads/fek8-old
   ```

2. Download the new ZIP (step 3) and unzip it. You get a fresh `fek8-main` folder in Downloads.
3. Move your models across, so you don't download 5 GB again, and run setup in the new copy:

   ```bash
   mv ~/Downloads/fek8-old/models ~/Downloads/fek8-main/ && cd ~/Downloads/fek8-main && bash fek8.sh setup
   ```

4. Copy anything you want to keep out of `~/Downloads/fek8-old/output`, then delete the `fek8-old` folder. Now `cd ~/Downloads/fek8-main && bash fek8.sh` always starts the new version.

---

## If something goes wrong

| What you see | What to do |
|---|---|
| `zsh: command not found: brew` | Homebrew isn't on your path yet. Run the **"Next steps"** commands Homebrew printed at the end of step 2, or close Terminal, open it again, and retry. |
| `fek8 needs Homebrew` | Do step 2 first. |
| `This Mac can't run fek8 yet` or `Setup stopped. Nothing was installed.` | Read the **✗** lines above it. Each says what's missing and how to fix it. Intel Macs and macOS older than 14 can't run fek8. |
| `fek8 needs Apple's Command Line Tools` | Run `xcode-select --install`, click **Install** in the window that opens, then run setup again. |
| `No such file or directory: fek8.sh` | You're in the wrong folder. Do the `cd` command from step 3 again, then run `ls` to check that you see `fek8.sh`. |
| `Run ./fek8.sh setup first.` | Do step 4, then step 5. |
| `Port 7880 is already in use` | fek8 is probably already running in another Terminal window. Use that one, or stop it there with **Control + C**. |
| A model download stops with an error | Check your internet connection and run `bash fek8.sh` again. Models that already finished are kept, and the unfinished one downloads again. |
| Live Cam shows nothing | macOS asks Terminal for camera access the first time. If you said no, open **System Settings → Privacy & Security → Camera**, turn on **Terminal**, then restart fek8. |
| "Forward stream to virtual camera" doesn't show up in other apps | Install [OBS Studio](https://obsproject.com), open it once, and click **Start Virtual Camera**. Then restart fek8. |
| It's very slow | Long videos take a while, and **Pro** and **Ultra** are much slower than **Fast** and **Fair**. Try a short clip on **Fair** first. On a Mac with 8 GB of memory, stay on **Fast** or **Fair**. |

## Remove fek8

Delete the `fek8` folder (or `fek8-main`). That removes fek8, its models and your results. Copy anything you want to keep out of the `output` folder first.

Homebrew, Python 3.11 and ffmpeg stay installed. Other apps may use them too, but if you want them gone, run `brew uninstall python@3.11 ffmpeg`.
