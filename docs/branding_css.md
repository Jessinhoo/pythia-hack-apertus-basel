# Branding: CSS look for the prototype

Reference for everyone who touches the app, the widget, the deck or the video. The prototype follows the public look of css.ch and of the myCSS app, so the jury sees how it would sit inside the CSS app. It stays marked as a prototype: no CSS logo, footer "Prototyp, kein offizielles Angebot der CSS".

Source of every value: the public stylesheets of css.ch (`/de/privatkunden.html`, main `style.css`) and of the myCSS web app (`my.css.ch`, `styles-*.css`, variables `--mycss_*`), read on 2026-12-05. Implemented in `src/app/tokens.css` (v3) and `src/app/theme.css`.

## Colors

| Token | Hex | Source | Use |
|---|---|---|---|
| `--py-blue-900` | `#00327D` | css.ch primary, `--mycss_color_blue` | text, headings, footer, cost bar "you pay" |
| `--py-blue-700` | `#0078BB` | css.ch links, `--mycss_color_cyan-aa` | links, hover |
| `--py-cyan-500` | `#00A4E0` | `--mycss_color_cyan-100` | gradient end, cost bar "insurer pays"; not for small text |
| `--py-blue-text-2` | `#4D70A4` | `--mycss_color_blue-70` | secondary text, placeholder |
| `--py-blue-10` | `#E6EBF2` | `--mycss_color_blue-10` | hover on light buttons |
| `--py-blue-5` | `#F2F5F9` | `--mycss_color_blue-5` | secondary buttons (like "Noch nicht registriert?") |
| `--py-app-bg` | `#F7F7F4` | `--mycss_color_background-primary` | page background |
| `--py-sand-200` | `#F2F2ED` | `--mycss_color_gray-warm-bright` | quiet surfaces |
| `--py-card-border` | `#E8E9E7` | `--mycss_color_card-border` | card outline |
| `--py-success` | `#007D57` / surface `#E6F4F0` | `--mycss_color_green-dark-aa` | "Zitate geprüft" |
| `--py-warning` | `#BB4D00` / surface `#FCF6F2` | `--mycss_color_system-orange` | "Nicht bestätigt" |
| `--py-error` | `#D53419` / surface `#FEE9E7` | `--mycss_color_system-red` | errors, always with icon |

Gradients:
- App (buttons, myCSS login): `linear-gradient(140deg, #00327D, #00A4E0)`
- Website hero (header band): `linear-gradient(to bottom right, #00327D 20%, #0078BB 70%, #00A4E0 100%)`
- Not used: the purple gradient `#8C439D -> #454F9A` and the accent colors magenta `#A40664`, purple `#5B317C`/`#9B50C8` (campaign colors on css.ch, not needed for a help assistant).

## Typography

- CSS uses **MuseoSans** (weights 100, 300, 500, 700), a licensed font. We do not ship it. The stack is `"MuseoSans", "Museo Sans", "Mulish", helvetica, arial, sans-serif`: MuseoSans if installed, otherwise **Mulish** (SIL Open Font License, Google Fonts), the closest free match.
- Headings light (300) and large, like css.ch (h1 48 px, weight 300); body 18 px weight 300; emphasis 500.
- Buttons: normal case, 16 px, weight 500 (myCSS). The website's small caps pills are no longer used.

## Shape and depth

- Buttons and inputs: radius 4 px (`--mycss_border-radius_s`); cards 8 px (`_m`).
- Shadow: soft, layered (css.ch cards). The header band keeps the website's rounded bottom right corner.
- Language pills (if added): round, active one on `--py-blue-10`.

## Components

- **Primary button:** app gradient, white text. **Secondary:** `--py-blue-5` surface, blue text, no border.
- **Answer card:** white on the sand page, tag, answer text, AI notice, cost bar, sources block on sand.
- **Help box in the footer** (as "Hilfe erhalten" in myCSS): Contact Center (Mo–Fr, 8 bis 18 Uhr) 0844 277 277, 24h medizinische Beratung +41 58 277 77 77, Notruf 144. Each row is a `tel:` link.

## Links in answers

`src/app/links.py` makes answer texts clickable:
- Swiss phone numbers (9 digits after `+41`, `0041` or `0`) become `tel:+41...`: a tap starts the call on a phone.
- 144 becomes `tel:144` only right after words like "Notrufnummer", "wählen Sie", "le", "il", "call"; amounts such as "CHF 144" never become links.
- `https://...` and css.ch / admin.ch / ch.ch addresses open in a new tab; e-mails become `mailto:`.
- The text is escaped first, so model output cannot inject HTML.

## Rules

- No CSS logo, no copied images; the event logo stays as before.
- Information never by color alone (tags carry a word, errors an icon).
- Contrast: blue text on white 12.6:1, white on the gradient start 12.6:1; cyan only for areas, not small text.
- New colors only via `tokens.css`; `theme.css` contains no hex values.
