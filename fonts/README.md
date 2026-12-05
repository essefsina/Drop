# Bundled fallback fonts — Drop v3.1.12 (item 7)

The PDF editor's bold/italic text must never depend on what a host
PC happens to have in its Fonts folder. The server (`dropit_convert.py`,
`_find_font_file`) still looks in the system font dirs FIRST — on a
normal Windows PC the real Arial / Times New Roman / Georgia / Verdana
/ Trebuchet MS files win — but if a styled file is missing there, the
search now falls through to THIS folder before giving up, so bold and
italic always embed a real bold/italic face instead of silently
rendering regular.

Contents (Liberation Fonts, metric-compatible stand-ins):

- `LiberationSans-Regular/Bold/Italic/BoldItalic.ttf` — stands in for Arial
- `LiberationSerif-Regular/Bold/Italic/BoldItalic.ttf` — stands in for Times New Roman / Georgia

License: SIL Open Font License 1.1 — see `OFL.txt` in this folder.
Source: the Liberation Fonts project (https://github.com/liberationfonts),
as shipped by Debian (`fonts-liberation`). Copyright (c) 2010 Google
Corporation, (c) 2012 Red Hat, Inc. — Reserved Font Name "Liberation".

Build note: `build.bat` passes `--add-data "fonts;fonts"` so the
PyInstaller exe carries this folder; from source it is found next to
`dropit_convert.py`. Do not delete this folder — without it a host
with no styled font files falls back to the Base-14 Helvetica/Times/
Courier faces (bold still works, but the family changes).
