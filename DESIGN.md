---
name: fek8
description: The Night Camera Roll. A near-black violet world lit by one flash of yellow, for a private Mac app and the page that introduces it.
colors:
  ground: "#100f15"
  surface: "oklch(0.205 0.014 290)"
  surface-raised: "oklch(0.245 0.016 290)"
  line: "oklch(0.97 0.01 290 / 0.1)"
  line-strong: "oklch(0.97 0.01 290 / 0.22)"
  text: "oklch(0.97 0.006 290)"
  text-secondary: "oklch(0.81 0.012 290)"
  text-tertiary: "oklch(0.68 0.014 290)"
  flash: "oklch(0.885 0.175 97)"
  flash-hover: "oklch(0.925 0.15 97)"
  flash-press: "oklch(0.83 0.17 95)"
  flash-ink: "oklch(0.22 0.04 85)"
typography:
  display:
    fontFamily: "Bricolage Grotesque, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "clamp(4rem, 9vw, 8.5rem)"
    fontWeight: 700
    lineHeight: 0.9
    letterSpacing: "-0.04em"
    fontVariation: "\"opsz\" 96"
  headline:
    fontFamily: "Bricolage Grotesque, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "clamp(2.5rem, 5.4vw, 4.25rem)"
    fontWeight: 700
    lineHeight: 0.98
    letterSpacing: "-0.035em"
  title:
    fontFamily: "Bricolage Grotesque, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "21px"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.015em"
  lede:
    fontFamily: "-apple-system, BlinkMacSystemFont, SF Pro Text, Helvetica Neue, system-ui, sans-serif"
    fontSize: "clamp(17px, 1.45vw, 19.5px)"
    fontWeight: 400
    lineHeight: 1.5
  body:
    fontFamily: "-apple-system, BlinkMacSystemFont, SF Pro Text, Helvetica Neue, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "-apple-system, BlinkMacSystemFont, SF Pro Text, Helvetica Neue, system-ui, sans-serif"
    fontSize: "15.5px"
    fontWeight: 600
    lineHeight: 1
  fine:
    fontFamily: "-apple-system, BlinkMacSystemFont, SF Pro Text, Helvetica Neue, system-ui, sans-serif"
    fontSize: "13.5px"
    fontWeight: 400
    lineHeight: 1.55
  mono:
    fontFamily: "ui-monospace, SF Mono, Menlo, monospace"
    fontSize: "13.5px"
    fontWeight: 400
    lineHeight: 1.6
rounded:
  chip: "6px"
  control: "8px"
  field: "12px"
  block: "16px"
  panel: "24px"
  pill: "999px"
spacing:
  gutter: "clamp(22px, 6vw, 96px)"
  bar-height: "72px"
  nav-height: "104px"
  action-gap: "12px"
  actions-top: "32px"
  list-top: "36px"
components:
  button-primary:
    backgroundColor: "{colors.flash}"
    textColor: "{colors.flash-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0 22px"
    height: "48px"
  button-primary-hover:
    backgroundColor: "{colors.flash-hover}"
  button-primary-active:
    backgroundColor: "{colors.flash-press}"
  button-quiet:
    backgroundColor: "transparent"
    textColor: "{colors.text}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0 22px"
    height: "48px"
  button-quiet-hover:
    backgroundColor: "{colors.surface}"
  nav-item:
    backgroundColor: "transparent"
    textColor: "{colors.text-secondary}"
    rounded: "{rounded.pill}"
    padding: "0 16px"
    height: "38px"
  nav-item-active:
    backgroundColor: "{colors.flash}"
    textColor: "{colors.flash-ink}"
  command-field:
    textColor: "{colors.text}"
    typography: "{typography.mono}"
    rounded: "{rounded.field}"
    padding: "5px 5px 5px 14px"
  copy-button:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.text-secondary}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "34px"
  copy-button-done:
    backgroundColor: "{colors.flash}"
    textColor: "{colors.flash-ink}"
  arrow-button:
    backgroundColor: "transparent"
    textColor: "{colors.text}"
    rounded: "{rounded.pill}"
    size: "46px"
---

# Design System: fek8

## Overview

**Creative North Star: "The Night Camera Roll"**

fek8 lives in the dark, the way a photo library does at night: a near-black ground with a violet cast, off-white type, and the pictures doing the talking. One colour is allowed to shout, a flash of yellow, and it only ever marks the thing you can do next or the place you are now. The app (`ui/theme/fek8.css`) established this world; the landing page (`site/`) inherits it and adds a display face and a sideways walk.

Density is low and calm. Surfaces are tonal steps of the same violet-black rather than boxes with borders, and controls are pills. Imagery is real: public-domain mask photographs on the landing page that dissolve into the ground at their edges, and a real 3D model of the disguise mark that turns on its own. Motion is a single soft ease-out (`cubic-bezier(0.16, 1, 0.3, 1)`) used for every state change, and the landing page's rooms fade and drift by their distance from the centre of the screen.

The mark is the disguise from `ui/theme/favicon.svg`: round glasses in off-white, a false nose and a moustache in the flash yellow.

**Key Characteristics:**
- One dark violet-black ground (#100f15 on the landing page), with tonal surfaces at the same hue (290).
- One flash yellow, for the primary action and the current state only.
- Bricolage Grotesque for display, set large and tight; the Mac system face for everything you read.
- Pill-shaped controls everywhere (999px).
- Photographs feather into the ground; they are never framed as cards.
- A real 3D model of the disguise, worn by the hero mask, shown in `<model-viewer>`.
- Landing page: four full-screen rooms on a horizontal snap track, each fading and drifting by `--s` and `--d`.

## Colors

A cool, violet-tinted night with off-white text and a single warm yellow accent.

### Primary
- **Flash Yellow** (`{colors.flash}`): the primary action (Get it on GitHub, the app's primary button) and the current state (the active room in the section nav, the progress line, the Copied confirmation, selected checkboxes and switches and the selected face ring in the app, focus rings, text selection). Hover lifts it lighter (`{colors.flash-hover}`), press drops it deeper (`{colors.flash-press}`).
- **Flash Ink** (`{colors.flash-ink}`): the dark brown-black text that sits on yellow. Text on Flash Yellow is always this, never white.

### Neutral
- **Night Ground** (#100f15): the page itself on the landing page; the top bar and bottom scrim fade into it. The app's own ground is a touch lighter (oklch(0.165 0.012 290)), with a deeper stage behind media (oklch(0.135 0.01 290)).
- **Surface** (`{colors.surface}`): the first tonal step up. Quiet-pill hover, inline code, the app's panels and blocks.
- **Raised Surface** (`{colors.surface-raised}`): one step higher. The copy button, the app's inputs and secondary fills.
- **Hairline** (`{colors.line}`): dividers in the facts list, the command field's border, the nav pill's border, the progress track.
- **Strong Hairline** (`{colors.line-strong}`): outlines on quiet pills, arrow buttons and step numerals.
- **Off-white** (`{colors.text}`): headings, primary text, icons.
- **Mist** (`{colors.text-secondary}`): body copy and inactive nav items.
- **Dusk** (`{colors.text-tertiary}`): fine print, credits, the consent line under the hero actions.

### Named Rules
**The One Flash Rule.** Flash Yellow marks the action to take or the state you are in, and nothing else: no yellow headings, no yellow backgrounds for sections, no yellow decoration. The only standing exception is the logo's nose and moustache.

**The Same Hue Rule.** Every neutral is the violet hue 290 at a different lightness or alpha. New surfaces step lightness on that hue; they do not introduce grey or blue.

## Typography

**Display Font:** Bricolage Grotesque, weights 500 to 700, self-hosted as woff2 (`site/assets/fonts/`, Latin and Latin Extended subsets), with the Apple system face as fallback.
**Body Font:** the system font (-apple-system, BlinkMacSystemFont, "SF Pro Text", "Helvetica Neue", system-ui).
**Mono Font:** ui-monospace, "SF Mono", Menlo.

**Character:** a quirky, ink-trapped grotesque set heavy and tight for the few big lines, against the plain Mac system face for everything that has to be read and followed. The app itself uses only the system face.

### Hierarchy
- **Display** (700, clamp(4rem, 9vw, 8.5rem), line-height 0.9, -0.04em, optical size 96): the one hero line, "Fake it." Capped so it never outweighs the photograph beside it.
- **Headline** (700, clamp(2.5rem, 5.4vw, 4.25rem), line-height 0.98, -0.035em, balanced wrap): one per room. Short, ending in a full stop.
- **Title** (700, 21px, line-height 1.2, -0.015em): step names; 19px on narrow screens. The wordmark beside the logo is the same face at 21px, -0.02em.
- **Lede** (400, clamp(17px, 1.45vw, 19.5px), line-height 1.5, max 30rem, Mist): the hero subhead.
- **Body** (400, 17px, line-height 1.55, max 32rem, Mist): room copy. Lists and step text drop to 15px, line-height 1.5.
- **Label** (600, 15.5px): pill text and fact terms. Nav items are 500 at 14px.
- **Fine** (400, 13.5px, Dusk): the consent line and credits (12.5px).
- **Mono** (13.5px, line-height 1.6): commands to copy and inline code.

### Named Rules
**The Two Voices Rule.** Bricolage Grotesque is for headings and numerals only; anything longer than a line is the system face.

## Layout

The landing page is a horizontal track: four rooms, each a full viewport (100vw by 100%), in a native `scroll-snap-type: x mandatory` container with `scroll-snap-stop: always`. Touch and trackpads scroll it natively; `site/main.js` turns a vertical wheel, arrow keys, Page Up/Down, Space, Home and End into whole-room steps. A room taller than the screen scrolls vertically first.

Each room holds its copy in a column (max 34rem, 62rem for the steps) inside a gutter of clamp(22px, 6vw, 96px), vertically centred between the top bar (72px) and the bottom navigation zone (104px). Photographs sit absolutely positioned against one edge of the room, alternating sides. Fixed chrome: the top bar (logo left, GitHub pill right), a floating section nav centred at the bottom, previous and next arrows at the gutters, and a 2px progress line along the bottom edge.

At 820px and below the bar shrinks to 64px and the nav zone to 88px, the arrows go, photos move to the top of their room and feather on all sides, copy aligns to the start, and the hint reads "Swipe" instead of "Scroll". The steps grid collapses to one column at 1080px.

**The fade and drift.** On every scroll frame `main.js` writes `--s` (signed distance of the room from the centre, -1 to 1) and `--d` (its absolute size) on each room. Copy fades by `1 - d × 1.6` and drifts `s × 9vw`; photos fade by `1 - d × 1.25` and drift `s × 14vw`, so they lag behind the copy; the 3D disguise moves with the hero photo it sits on. Under reduced motion the rooms still fade but nothing drifts, slides or nudges.

**The One Idea Per Room Rule.** Each room carries one headline and one idea. New content earns a new room, not a longer one.

## Elevation & Depth

Depth comes from tonal layering on the violet hue and from light falling off into the dark, not from shadows. Surfaces sit flat; the only shadow on the landing page is the soft drop under the floating section nav. The app adds a small, soft shadow vocabulary for things that float over content.

### Shadow Vocabulary
- **Float** (`box-shadow: 0 10px 30px oklch(0 0 0 / 0.35)`): the floating section nav on the landing page.
- **Pop** (`box-shadow: 0 12px 40px oklch(0 0 0 / 0.35)`): app menus and toasts.
- **Lift** (`box-shadow: 0 1px 4px oklch(0 0 0 / 0.3)`): the selected app tab.
- **Knob** (`box-shadow: 0 4px 16px oklch(0 0 0 / 0.35), 0 1px 3px oklch(0 0 0 / 0.3)`): the app's before/after handle.
- **Edge** (`box-shadow: 0 0 0 1px oklch(0 0 0 / 0.18)`): a dark hairline that keeps the before/after divider line visible on light pictures.
- **Thumb** (`box-shadow: 0 1px 3px oklch(0 0 0 / 0.4)`): the small thumb on the before/after range.

The top bar and the bottom scrim are gradients from 94% and 92% ground to transparent, so content passing under them fades rather than collides.

**The Fall-off Rule.** Things recede by fading into the ground: scrims, feathered photos and the room fade. Shadows are kept for the few things that float.

## Shapes

Every control is a pill (999px): buttons, nav items, the nav itself, app tabs, chips and switches. Round things are circles: arrow buttons, step numerals (32px, a 1.5px Strong Hairline ring), face thumbnails in the app. Containers have soft corners: 12px for command fields and the app's media previews, 16px for app blocks, 24px for app panels; small controls inside them take 8px, inline code 6px.

Atmospheric photographs have no shape of their own. Each is clipped by two intersected CSS masks (a radial ellipse and a linear edge fade) so it dissolves into the ground on the side facing the copy.

**The Pill Rule.** If you can press it, it is a pill or a circle.

## Components

### Buttons
Pills, calm at rest, a quick scale on press.
- **Shape:** fully rounded (999px), 48px tall, 22px side padding, 15.5px semibold system text.
- **Primary:** Flash Yellow with Flash Ink text; one per room at most. Hover goes lighter, press deeper.
- **Quiet:** transparent with a Strong Hairline outline and Off-white text; hover fills with Surface. Used for the second action (Mac setup guide, Back to start).
- **Bar pill:** the quiet pill at 40px with 16px padding and a translucent dark fill, for the GitHub link in the top bar.
- **Press:** scale(0.97). All transitions 160ms on the soft ease-out.
- **Focus:** a 2px Flash Yellow outline, 3px offset.

### Section nav
A floating pill at bottom centre on a near-opaque dark fill with a Hairline border and the Float shadow. Items are 38px pills in Mist; hover goes Off-white; the current room is a Flash Yellow pill with Flash Ink text. Under it, a 2px progress line fills with Flash Yellow as you move along the track. Arrow buttons (46px circles, Strong Hairline outline) sit at either gutter and disable at the ends.

### Command field
A 12px-rounded strip on a near-opaque dark fill with a Hairline border: the command in mono on the left, a copy button (34px, 8px corners, Raised Surface, Mist text) on the right. When the command is longer than the field it fades out at the cut edge until scrolled. Pressing Copy turns the button Flash Yellow, reading "Copied", for 1.6 seconds.

### Numbered steps
An ordered list in two columns (one below 1080px): a circled numeral in the display face, a Title-sized step name, a line of body, and a command field where there is something to type.

### Facts list
A definition list between Hairline rules: the term in semibold Off-white (11rem column), the detail in Mist. It stacks on narrow screens.

### Feathered photograph
A public-domain mask photograph (CC0, rawpixel) set against one edge of a room, decorative (`aria-hidden`), masked so it dissolves into the ground and never shows a frame, border or corner. It may be desaturated or dimmed (0.55 to 0.6 opacity) when it sits behind text. Each file carries a provenance sidecar (`*.webp.json`).

### Before/after demo
The app's compare, on the landing page's About room: an openly licensed AI-generated photo of a woman who does not exist, and the same one after fek8, in a 12px-rounded frame (it is working media, not atmosphere). A white 46px circular handle on a 2px line, Before and After tags on a dark fill. It rests in the middle, half old face and half new, and sweeps there once when the room first opens (not under reduced motion). A mouse can drag anywhere on the picture; on touch only the handle drags, so swipes still change rooms. Arrow keys, Page Up/Down, Home and End work on the handle.

### The 3D disguise
The fek8 mark as a real GLB model (`site/assets/3d/disguise.glb`) in `<model-viewer>`, worn by the white mask in the hero. Its stage is placed in the photo's own pixels (`--k`, `--fx` and `--fy` in `styles.css`), so the lenses stay on the mask's eyes at every size, tilted 11° with them; the photo is dimmed to 0.66 brightness so the off-white glasses stand out. It turns slowly on its own (22°/s) in a neutral environment, with no contact shadow. With a fine pointer you can drag it; on touch the swipe stays with the track. The viewer script loads after the page itself, so the headline and mask never wait for it, and without it the mask stands alone. Its three parts (glasses, nose, moustache) come together when it first appears and drift apart as Home leaves: the GLB carries an `assemble` animation (and `assemble-narrow` for the narrower stage used here) and `main.js` sets its time. Under reduced motion the parts stay together and auto-rotation stops.

## Do's and Don'ts

### Do:
- **Do** keep every neutral on hue 290 and step surfaces by lightness (Surface, then Raised Surface).
- **Do** put Flash Ink on Flash Yellow, every time.
- **Do** make every pressable thing a pill (999px) or a circle, with the 2px Flash Yellow focus outline.
- **Do** feather atmospheric photographs into the ground with intersected radial and linear masks, and keep a provenance file beside every shipped image.
- **Do** drive any new landing-page room from `--s` and `--d` so it fades and drifts with the others, and keep the fade when motion is reduced.
- **Do** use the one ease, `cubic-bezier(0.16, 1, 0.3, 1)`, for state changes (160 to 200ms).
- **Do** keep the consent line on every surface: "Only use faces of people who said yes."

### Don't:
- **Don't** use Flash Yellow for headings, section backgrounds, illustrations or decoration; it is the action and the current state only.
- **Don't** frame atmospheric photographs as cards, with borders, corners or drop shadows. (Working media in the app, the user's own photos and videos, do sit in 12px-rounded previews.)
- **Don't** set body text or labels in Bricolage Grotesque, or set the display face below the Title size.
- **Don't** put white text on yellow, or introduce a second accent colour.
- **Don't** stand in a flat image or a video for the 3D disguise; it is the real model in `<model-viewer>`.
