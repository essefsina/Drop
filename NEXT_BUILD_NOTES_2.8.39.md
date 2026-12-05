# Drop — Notes for next build (2.8.39 / 2.6.113)
Saved Nov 7, 2026 ~3:38 PM PT from Essef's feedback (photo IMG_20261107_153541). DO NOT BUILD YET — notes only, build when he says go.

## 1. Save Password option gone from APK + MB
- APK: the Save Password option is gone. It must be there: save the password if checked, do NOT save if not checked.
- Coming back after disconnecting from a session where Save Password was NOT checked must NOT auto-fill the password.
- Same for MB (mobile web) — MB is also missing the Save Password option now.
- PC web HAS the Save Password option (keep it).
- PC web also needs a Disconnect option in the menu.

## 2. Login must always open the Upload tab
- Logging in from the login screen sometimes lands on the Saved files tab.
- It must ALWAYS open the Upload tab on MB and APK.

## 3. Remove Open Folder / Change Folder from the Files tab (web PC version)
- The Change Folder and Open Folder buttons on the Files tab (web PC version) don't make sense — remove them, they don't do anything there.

## 4. Saved on this device — files must open from device storage, not preview
- Opening a file from Saved on this device opens a preview, and clicking Open does nothing for any file — it just opens another preview (MB and desktop web).
- For MB and PC web, saved files must be tracked against the device's folder: if the device's folder removes that item, it must NOT appear in Saved at all; if it still appears, it must say "file has been removed".
- Meaning: saved files open from the device's storage, and clicking Open must open in the mobile's default app / Windows' default app, for both MB and PC web.
- PC web version: the Delete button should be on the RIGHT and RED, and "Saved on this device" should be in the MIDDLE (same header layout as MB).

## 5. Red marks on the photo
- First circle: saved passwords are NOT showing in the web version (address dropdown lists addresses 10-0-0-85-8000, 231, 1234 but no saved-password state/dots). They must show.
- Second circle (size): the mobile web version must fit ALL the cards without having to scroll — automatically scaled based on different devices. APK size is OK, no change there.

## 6. Starred button toggle state + greyed-out stars (UI only)
- Clicking Starred is barely understandable whether it is toggled or not, in both dark and light mode — make the toggled state clearly visible on both themes.
- If the permission to star notes has been removed, the star is greyed out (correct) — but it must be STARRED greyed out: starred notes must still show as starred (from the host) even while greyed out. For unstarred notes, leave as is — just greyed out if the permission is removed.
- UI only — no permission or starring behaviour changes.
