# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

The fek8 app is Python with Gradio. The landing page is plain static HTML, CSS and JS in `site/`, published on GitHub Pages (the user's choice, 2026-12-15).

## Users

Mac users who want to try fek8: they're curious about replacing a face in their own photos, videos or webcam and want to run it privately on their Mac. The landing page's job is to get them to the GitHub repo and the Mac setup guide.

## Product Purpose

fek8 ("fake it") is a local app that puts one person's face onto another person in photos, videos and a live webcam, and keeps reusable face sets. Success means a Mac user installs it from the guide and makes their first swap without help.

## Positioning

Everything runs on the user's own Mac. By default it listens only on 127.0.0.1, never opens a public link and sends no analytics. It's free and open source under AGPL-3.0, a fork of roop-unleashed.

## Capabilities and Constraints

- Photos & video, Live Cam, Face Sets, Extras (trim, join, GIF, repair), Settings.
- Runs on Apple Silicon with Apple's CoreML acceleration.
- Never use the common two-word name for this kind of tool anywhere: it's a company's name. Say what fek8 does instead ("puts one person's face onto another").
- Licence: AGPL-3.0 (not MIT).

## Brand Commitments

- Name: fek8, said "fake it".
- Logo: the disguise (glasses, false nose, moustache) in `ui/theme/favicon.svg`.
- Consent comes first: every surface states that you only use faces of people who said yes.

## Evidence on Hand

- README.md and docs/run-on-mac.md: real install steps and the responsible-use text.
- No testimonials, user counts or benchmarks exist. Don't invent any.
- Socials: X, Telegram and GitHub are shown as logos only, with no links yet (the user's choice).

## Product Principles

1. Private by default: say what stays on the Mac, and keep it true.
2. Consent before cleverness: the responsible-use message is never hidden.
3. Plain words: Mac users new to Terminal must be able to follow every step.
