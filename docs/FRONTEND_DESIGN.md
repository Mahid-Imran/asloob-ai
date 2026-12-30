# Web interface design

The SRS web-interface requirement (FR25 in ASLOOB_AI_SRS_com.docx) specifies
HTML, CSS, JavaScript and React.js with responsive layouts and Urdu right-to-left
rendering. This frontend uses React JSX/JavaScript and CSS, built by Vite.
Flutter remains the separate mobile target. This visual refresh adds no runtime
dependencies and does not change authentication, scoring, model calls or storage.

## Shared presentation

`frontend/src/styles.css` contains the base layout and application styles.
`frontend/src/theme.css`, loaded after it, provides a shared navy, teal and ivory
presentation across public pages, accounts and the protected workspace. Exact
and semantic evidence keep separate gold/violet treatments. Labels and icons
remain present so color is not the only way to distinguish results.

The sidebar, header, upload form, pricing, report panels and writing review use
consistent borders, typography, spacing and shallow shadows. Existing responsive
navigation and forms remain in place. The additional theme breakpoints are
1250, 1050, 800 and 560 pixels.

## Depth and interaction

`DepthSurface.jsx` adds bounded pointer-responsive perspective to the illustrative
report and decorative dashboard document. Animation work is coalesced with
requestAnimationFrame and cancelled on exit/unmount. Touch devices and users
requesting reduced motion do not receive pointer-driven movement. Keyboard focus
flattens the report surface; its buttons remain ordinary keyboard-accessible
controls. There are no continuous decorative animation loops or WebGL assets.

The home-page report preview switches between exact-word and meaning-based
examples, with explicit example labels. It makes no API/model calls and does
not present its sample percentages as live results. Dashboard quick actions
link to the real upload, writing-review and report-library routes; existing
account-specific metrics still come from the backend.

Urdu text retains `lang="ur"`, `dir="rtl"` and the existing Arabic font stack.
Motion preferences, focus outlines, disabled states and error messages remain
supported. Exported DOCX styling and backend similarity definitions are unchanged.

## Verification

```powershell
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

React tests cover preview switching without provider calls, reduced-motion
behavior and cleanup, together with the existing login, report, account and
paraphrasing flows. Browser automation was unavailable during this refresh;
desktop/mobile visual inspection should be completed in a connected browser
before merging. Model quality and corpus performance are separate evaluations.
