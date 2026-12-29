# Titan 2 Elite: concrete facts for Plektra QA runs

Fork-only (never in an upstream PR). Maintained by agents during QA runs on the maintainer's Titan 2 Elite.
Each fact: what, how it was established, date. Update in place; mark superseded facts instead of deleting.
FIRERPA install and the HITL harness spec: `qa/firerpa-hitl.md`.

## 1. Device access
1. adb: over TCP 5555 (Tailscale and LAN) and USB; addresses and serial are in the maintainer's local agent notes,
   not here. `scripts/github-install-latest` treats the transports of one phone as one device (ci/base a0193313).
2. adb TCP 5555 and `adb_allowed_connection_time=0` are deliberate on the maintainer's phone; never reset them.
3. Package `rocks.pkb.plektra.djb`, label "Plektra djb"; IME service
   `rocks.pkb.plektra.djb/rocks.pkb.plektra.inputmethod.PhysicalKeyboardInputMethodService`
   (`settings get secure default_input_method`). Never `am force-stop` / `am start -S` it: kills the IME, Android
   switches keyboards.
4. stableDebug builds are debuggable: `adb exec-out run-as rocks.pkb.plektra.djb cat shared_prefs/plektra_prefs.xml`
   and `run-as ... sh -c 'cd files && find .'` work (2026-11-14).
5. The system property `log.tag` is `I`, so every app `Log.d` (KeyProbe, Plektra's keyDelivery trace) is dropped at
   write time and never reaches logcat. Before a capture: `adb shell setprop log.tag.KeyProbe D` and
   `adb shell setprop log.tag.PlektraInputMethod D` (lasts until reboot). Found in QA S4, 2026-11-14.

## 2. Physical keys (scan codes; KeyProbe + `getevent -lt`, 2026-11-14)
1. Keycaps are factory. Printed ⏎ Enter = scan 28. Printed right ⇧ = scan 54. Printed Fn = scan 251 (FUNC3).
   Sym = scan 253 (AGUI_SYM). Home = printed ○ circle key, scan 102 (KEY_HOME; vendor keycode 407, see 3.7).
   Back = scan 158 (by convention the printed △ triangle and □ square are Back and Recent; not verified).
   Orange side key = ff_key 249 (vendor "Func1").
   Volume = gpio-keys 115/114. Power = ff_key 116.
2. Name keys in prompts, shades, speech and question cards with the harness convention (README "Naming keys"): key tokens
   such as `<Ctrl+A>` that render as "your Ctrl" plus a "Keycaps: hold Fn, tap A." line, because a key passes three layers
   (printed keycap, vendor remap 3, Plektra remap 4.2). `just qa-keys "<Ctrl+A>"` prints both versions; the keymap is read
   from the phone (vendor `getprop` plus Plektra's stored rules, read-only) or from `qa/keymaps/titan2-elite-baseline.yaml`.
   Keep the keycap table in that profile in step with 2.1 and 3.5 (djbclark, 2026-11-15).
3. Input devices (`getevent -i`, 2026-11-14): event5 "TitanKey" (keys), event4 "touchPad" (the keyboard's touch surface:
   resting a finger on the keys produces BTN_TOUCH there), event6 "fts_ts" (screen), event7 "ff_key", event0 "gpio-keys"
   (volume), event1 "mtk-pmic-keys", event3 "hall_sensor". During a key batch, `adb shell input tap` on the screen sometimes
   did not register (3 tries) while event4 had touches; asking the operator to lift fingers between presses and retrying
   up to 15 x 0.5 s fixed it (18/18). Cause not proven.

## 3. Vendor key layer (com.agui.shortcutsettings, Settings → Shortcut keys → Key setting)
1. The firmware remaps before any app sees the key. What a key now types is in
   `persist.sys.agui_programmable_<key>_key` (getprop; Android keycode). Function choice is in
   `Settings.System <key>_programmable_key_function` (+ `_enable` for some keys). Plektra reads these in
   `toolbox/KeyInventory.kt`. Absent property = native key (per KeyInventory's comment; to verify on a factory key).
2. Function codes, inferred 2026-11-14 by pairing each key's `_function` with the keycode it types:
   1 = Ctrl key (113 CTRL_LEFT), 2 = Sym key (63 SYM), 3 = Back key, 4 = Media key (85 MEDIA_PLAY_PAUSE),
   5 = Tab key (61 TAB), 6 = Home key, 7 = Shift key (59 SHIFT_LEFT), 8 = Alt key (58 ALT_RIGHT).
   Other menu entries (codes unknown): None, Magic key, Meta key, Power key, Comma, Period, Number 0, Letter key.
   Source of the menu: aapt2 dump of the vendor APK (`edit_key_*` strings). Note: "Alt key" types ALT_RIGHT (58),
   "Shift key" types SHIFT_LEFT (59), whichever physical key it is assigned to.
3. Keys the vendor screen lists: Left shift, Right shift, Left alt, Right alt (string exists), Fn, Sym, Func1,
   Func2, Home, Back, Recent, Space, PTT, Camping lamp, Subscreen control (not all exist on this phone).
4. djbclark's mapping as of 2026-11-14 03:25 (local snapshot):
   left ⇧ → Alt key (types 58), right ⇧ → Alt key (58), Alt → Shift key (59), Fn → Ctrl key (113),
   Sym → Sym (63), Recent → Tab (61), Func1/orange → Media (85), Home/Back programmable off.
5. Test baseline set 2026-11-14 05:0x (one key at a time, each checked with getprop): left ⇧ → Shift key (59),
   right ⇧ → Shift key (59), Alt → Alt key (58 ALT_RIGHT), Fn → Ctrl (113), Sym, Recent → Tab, Func1 → Media kept.
   Changes in the vendor screen take effect at once (property and `_function` update immediately, no reboot).
6. Plektra recommends Fn → Ctrl ("Map Fn to Ctrl … recommended for Titan 2 Elite", Toolbox, string
   `fn_ctrl_map_description`). Plektra's nav mode then runs on held Fn-as-Ctrl (Fn+S = DPAD_LEFT).
7. The ○ Home key goes through the vendor shortcut layer (A85ShortcutFunction in com.agui.shortcutsettings), not
   straight to Android: short press = Home, long press (~0.5 s) = Recents (KEYCODE_APP_SWITCH), double press = Back.
   Home is injected only after the double-press window closes, ~0.5-0.7 s after ○ is released (QA S6, 2026-11-14).

## 4. Plektra storage
1. `shared_prefs/plektra_prefs.xml` (main), `embedded_adb.xml` (toolbox revert records), `app_list_cache_prefs.xml`,
   `perf_img_scale.xml`, `recent_emojis_prefs.xml`; device-protected `/data/user_de/0/rocks.pkb.plektra.djb/
   shared_prefs/direct_boot_keyboard_config.xml` (layout, modifier latches, currency symbol, profile override).
2. Key remaps: on current `plk/main` (`key-remap-v2`), active remaps are stored as boolean prefs such as
   `key_remap_swap_shift_right_enter` (see §16.1; `qa/plektra_qa/keys.py` reads these). Superseded v1 format:
   `hardware_key_remaps` JSON (`{"v":1,"profiles":{"titan2elite_qwerty":{"rules":[...]}}}`), where "Swap right Shift
   and Enter" was `{match:scan, scan:54, key:60, to:66}` + `{match:key, key:66, to:60}`. Stale v1 JSON may still sit
   in `plektra_prefs.xml` after an upgrade and is ignored when `key-remap-v2` is active.
3. `files/`: `ctrl_key_mappings.json` (nav mode), `user_defaults.json` (user word list), `dictionaries_serialized/
   custom/`, `keyboard_layouts/`, `theme-images/` (created by a restore, may be empty).
4. Backups: `/storage/emulated/0/Documents/Plektra/plektra-backup-YYYYMMDD-HHMM.zip` (prefs/plektra_prefs.json,
   files/*, theme-images/manifest.json, backup_meta.json).

## 5. Reset all settings (plk/reset-settings 7af9389a; device-tested 2026-11-14 on djb-20261114.0856-0ff87be5)
1. Search "factory" finds the row and highlights it in Advanced. Back up now → saves ZIP → confirm dialog.
   Reset stays disabled with "rese"; enabled with "reset"; toast shown; Plektra stays the IME.
2. From the restored 61-key state it removed 31 keys (incl. `hardware_key_remaps`, `keyboard_layout`, autocap,
   trackpad, launcher shortcuts) and kept the same 30 both times (ring/backlight, titan2_*, privileged backend,
   user_dictionary_entries, tutorial/migration markers). `ctrl_key_mappings.json` reverted to the asset default;
   `user_defaults.json` unchanged. Restore of the 04:25 ZIP brings all 61 back.
3. Pref/file snapshots before and after are kept locally with the QA run.

## 6. Modifier behaviour observed with real keys (2026-11-14, after Reset all, swap on, baseline 3.5)
1. A plain quick tap of printed Alt arms a one-shot Alt: a blue rounded line appears at the left edge of the screen
   (most likely Plektra's modifier indicator), the next letter types its Alt symbol (`a` → `*`), and the line goes.
2. Alt held over a quick tap of a Shift (printed left ⇧, or printed ⏎ remapped to Shift) then released behaves as
   an Alt tap: the next `a` types `*`. Shift is a modifier, so the hold counts as a tap.
3. Alt held over a quick tap of printed right ⇧ remapped to Enter (313 ms roll) types the new line and does NOT
   arm Alt; the next `a` types `A` (auto-capitalise first letter defaults to on).
4. So QA finding F2 (12a, injected run) does not reproduce as a remap bug with real keys; it was the default
   one-shot-Alt-on-tap behaviour.
5. When asking an operator to press a key, also say where it is: printed right ⇧ is on the right side of the
   keyboard, printed left ⇧ in the bottom-left corner (2026-11-14: "printed right ⇧" alone was misread).

## 7. Dialog without a text field (QA S3 / F3, Calculator ⋮ → Choose theme, 2026-11-14)
1. With Cancel focused (via Tab), printed right ⇧ (raw KEY_RIGHTSHIFT) and printed ⏎ (raw KEY_ENTER) each moved the
   focus back to the first item ("System default") instead of activating Cancel. No Plektra editor is bound there
   (`dumpsys input_method`: `mServedView=null`, `mInputShown=false`). Cause (isolated 2026-11-14, see 5): the press
   woke the keyboard backlight, which relaunched Calculator and rebuilt the dialog. Not a Plektra effect.
2. The Recent key arrives raw as KEY_APPSELECT; the vendor layer turns it into Tab (61) above the kernel.
3. Space never appears on the keyboard input device in `getevent` (Space is also the fingerprint sensor; vendor
   package `com.agui.spacebarkey`). Outside a text field, pressing it left Calculator and showed the launcher page
   Calculator was opened from (more than Back, which only closes the dialog). Do not use Space as a control key.
   - **Inside a text field when `inputShown=false` (2026-11-26, upstream `Hardware keyboard only` mode, #228):**
     with vendor prop `persist.sys.space_key_gohome=1` and Plektra suppressing its IME window (`inputShown=false`),
     pressing `KEYCODE_SPACE` (scanCode 57) inside an active text editor caused `system_server`
     (`A85ShortcutFunction` / `AguiKeyboardShortcut`, uid 0) to fire `ACTION_MAIN` / `CATEGORY_HOME`, exiting
     directly to the Home launcher. With `inputShown=true` on the same build and field, Space typed normally.
4. Screen trackpad (`screen_trackpad_enabled`) was on before Reset all and is off after it (default false);
   `nav_mode_ctrl_hold_enabled` was true before and is back to its default after.
5. **A key that wakes the keyboard backlight changes the configuration and relaunches the foreground activity.**
   Evidence (logcat main/system/events, one press of printed right ⇧ in the Choose theme dialog): `InputReader`
   `aguiSetProgrammableKey` scan 54 → 59, then `KeyboardLightController: pressKeyToPowerOn` (+9 ms), then
   `ActivityTaskManager: Config changes=30` (keyboard | keyboardHidden, +30 ms), then
   `wm_relaunch_resume_activity … Calculator,30`. The relaunched dialog puts focus back on its default item. An app
   that does not declare `configChanges="keyboard|keyboardHidden"` loses its focus/dialog state this way. IMEs see it
   as `onConfigurationChanged` with diff 0x30. Adding an input device (for example a uinput test keyboard) does the same.
   It also goes the other way: a press of the printed Recent key (vendor Tab, scanCode 580, not on the keyboard
   device) was followed within 40 ms by `Config changes=30` to `-keyb/v/h` (keyboard NOKEYS, hard keyboard hidden)
   and another relaunch; the next printed right ⇧ press switched it back to `qwerty/v/v` and relaunched again.
   So alternating the Recent key and keyboard keys can relaunch the app on each press. Waking the keyboard first
   does not avoid it. Keyboard-focus tests need an app that handles `keyboard|keyboardHidden` itself
   (`dumpsys package` does not show `configChanges` on this phone: `adb pull` the APK from `pm path <pkg>` and
   read `android:configChanges` with `aapt2 dump xmltree --file AndroidManifest.xml`; bits 0x30 must be set), or
   the result reflects the relaunch, not the key.
6. `getevent -lt` timestamps are CLOCK_MONOTONIC; converting them with `/proc/uptime` (CLOCK_BOOTTIME) drifted by
   about 11 s here. Use the vendor `InputReader` lines in logcat to line keys up with other log events.
7. **Config-safe retest (QuickEdit `com.rhmsoft.edit.pro`, ⋮ → Visual Styles: radio list, CANCEL/OK, no text field;
   its `MainActivity` declares configChanges 0xdb0, which includes keyboard|keyboardHidden).** The `Config changes=30`
   flips still happen on Recent and on backlight-waking presses, but QuickEdit is not relaunched (only the launcher
   is), and the printed Recent key (vendor Tab) moves focus through the list to CANCEL normally. With CANCEL focused,
   printed right ⇧ (with Plektra's "Swap right Shift and Enter" on) did **nothing**: the vendor delivered it as
   `KEYCODE_SHIFT_LEFT` (scanCode 54, the vendor "Shift key" mapping), and Plektra logged nothing for it. This is
   Android by design, not a phone setting: a stock AlertDialog with no text-input view sets `FLAG_ALT_FOCUSABLE_IM`
   (AOSP `AlertController`), so the window has no IME focus and `ImeFocusController` passes keys straight to the app
   (`mServedView=null`; the `fallbackInputConnection` in dumpsys is only the client's registered fallback, not an IME
   session). So **IME-level key remaps (Plektra's included) cannot act in such dialogs**; the key acts as whatever
   the vendor layer maps it to. Remapping there would need an AccessibilityService with key filtering (consume) plus
   injection (e.g. the Shizuku broker), as Key Mapper does. Plektra's scan-code rule (54) itself survives the vendor
   rewrite to keycode 59. Stock Settings has few config-safe activities
   (homepage and Wi-Fi/network dialogs); Calculator, Keep, Clock, Contacts, Dialer and Files have none.
8. `config_preventImeStartupUnlessTextEditor` resolves to `false` on this phone (`adb shell cmd overlay lookup android
   android:bool/config_preventImeStartupUnlessTextEditor`, overlays applied), so Android keeps the IME session in
   ordinary non-text windows; only windows flagged `FLAG_ALT_FOCUSABLE_IM` (text-less AlertDialogs, list popups)
   bypass the IME.
9. Screen trackpad (trigger Left Shift = bottom-left corner key, scan 42; hold) in that QuickEdit dialog: holding the
   trigger and swiping does nothing, and Plektra logs no `ScreenTrackpad: activated` (2026-11-14). The trigger is read in
   the IME's key path and moves are DPAD sent through the IME's InputConnection, so like the remaps it cannot act in
   text-less dialogs. In a Keep note the same hold + swipe moves the cursor (activated logged per hold). Quick taps of
   the trigger can arm Plektra's one-shot Shift, after which the next drag selects instead of moving.

## 8. Remapped key release lost in a restartInput gap (QA S4; fix 47e15a70 on plk/key-remap-v2)
1. Repro: KeyProbe mode "restart 1x", N=100 ms, "Swap right Shift and Enter" on, press printed ⏎ (acts as Shift) so the
   release lands between the app's restartInput and the IME's onStartInput(restarting): about 150-160 ms on this phone
   (a ~100 ms tap releases before the restart, ~260 ms after the start). Hand timing misses often. A person is
   asked for at most 3 tries unless the batch states why it needs more (qa/README.md section 6), so drive the timing by
   script where possible.
2. Before the fix (djb-20261114.0856-0ff87be5): app log `sendKeyEvent on inactive InputConnection`, KeyProbe `held: A=[SHIFT_RIGHT]` for good.
3. After (djb-20261114.1333-6275dd3f, 2026-11-14): same warning, then Plektra re-sends a CANCELED UP through the new
   connection (`route=new (sent again)`, `cancelled UP ... taken=true`); KeyProbe `held=[]`. PASS.

## 9. Held remapped keys across focus changes (QA S5-S8, djb-20261114.1333-6275dd3f, 2026-11-14)
Only "Swap right Shift and Enter" on: printed ⏎ (scan 28) types SHIFT_RIGHT(60), printed right ⇧ (scan 54) types ENTER(66).
1. S5, roll ⌫ down, ⏎ down, ⌫ up, ⏎ up across a KeyProbe restartInput: 7/7 valid rolls PASS (DEL UP delivered with
   meta=0x81, not CANCELED; nothing held after). In 5 of them the app saw the held Shift arrive as `UP ... CANCELED`
   (flags 0x24) when the connection was replaced; the IME-side Shift state stayed intact.
2. S6, hold ⏎ in a Keep note and press ○ Home: ⏎ released on the launcher shows no Plektra shortcut sheet, and the
   next letter back in Keep types lower case. PASS.
3. S7, hold ⏎ and pull the notification shade down: the app gets `UP SHIFT_RIGHT(60) ... CANCELED`, nothing stays
   held; right ⇧ then types ENTER(66) scan 54 with meta 0, ⏎ types SHIFT_RIGHT(60) scan 28. PASS.
4. S8, hold right ⇧ in a Keep note until new lines repeat, switch to Chrome with the recents gesture, release: Chrome's
   address bar stays empty and the next `a` is lower case. PASS. (Chrome has to be in recents first.)
5. Auto-rotate (`settings system accelerometer_rotation`) was once found back at its default 1 (written by
   pkg:android, defaultSystemSet:true) with no agent or Plektra code touching it; cause unknown. Later flips were
   the operator's Quick Settings rotation tile, which shows "0°" when locked.

## 10. First letter lost after the printed Recent key (vendor Tab) in Pinnote: with both keyboards (2026-11-25)
The app relaunch is the likely cause; it is **not specific to Plektra**. Not seen in an app that handles the keyboard
configuration change itself.
1. First seen in one recorded run, two attempts, Pinnote note editor, cursor in the body: press printed Recent (□; vendor
   Tab, moves the cursor to the title), then type `beta`. The title read `Eta` after both. `getevent` showed the B key
   about 1.7 s after the Recent press, with no Backspace or Delete between B and E. In attempt 1 a B appeared in the
   title, then the title went back to its empty hint before E arrived; in attempt 2 no frame shows a B. In both attempts the keyboard's touch surface
   reported a contact around the B press.
2. Test bench (button-bar app, handles `keyboard|keyboardHidden` itself), Plektra, `qa/suites/tab_first_letter.yaml`:
   10 of 10 tries kept the first letter.
3. Pinnote with Plektra, `qa/suites/smoke_chords.yaml` trial 6: 1 of 1 failed (`Eta`).
4. Pinnote with the stock Kika keyboard (`com.iqqijni.bbkeyboard`), same steps, a new note per try: 3 of 3 failed
   (`Ta`, `Eta`, `Eta`).
5. Pinnote's `NoteEditActivity` declares no `configChanges` (`aapt2 dump xmltree`). In every Kika try, and in the
   Plektra trial 6 log, `configuration_changed 48` and `wm_relaunch_resume_activity … NoteEditActivity,30` appeared
   twice per try, 1-1.7 s apart (consistent with section 7 item 5: one at the Recent press, one at the first letter;
   key times were not lined up with the log).
6. Tab from a keyboard key instead (Plektra Ctrl+T, `qa` run 2026-11-25, 3 tries, Pinnote, cursor in the body): focus
   moved to the **⋮** button of the bottom bar, not to the title, and the typed letters appeared in neither field.
   Logcat showed no configuration change and no relaunch during the tries. So the Tab-to-title behaviour in item 1
   probably comes from the relaunch (not proven), and this run says nothing about the first letter.
7. In the interrupted batch 10 screen recording, tries 1 and 3 of vendor Tab, left Shift, pause, then typing
   each showed `Beta` in the title while the body still showed its placeholder. The software keyboard was
   visible in both attempts. The harness read the body, so it could not score the title. The screen recording
   did not show a try 2 prompt. These two attempts kept the first letter with the extra Shift press; they
   do not establish whether that press or the pause was responsible.


8. Follow-up on Android 16 firmware V02.00.06, Plektra 26.09 and test bench 0.3.0: all three
   guided Pinnote trials kept the first letter after vendor Tab, a left Shift press and a two-second wait.
   The revised harness scored the field that had focus after Tab. This verifies that sequence on this
   setup. The original sequence without the Shift press remains a separate case.

## 11. Interrupted batch 10 (2026-11-25)
1. Trial 10 sent three Android Right Alt events (key code 58, scan code 56) in the positions where the
   prompt called for Shift. The bench captured `x *!9d`. This does not exercise the Caps Lock sequence.
2. Trial 13 advertised the printed right ⇧ for Enter. The bench received Left Shift (key code 59, scan code
   54) before and after IME handling and showed `aB`, without a newline. The subsequent live keymap read
   still rendered that keycap as Enter. The observed mismatch needs a fresh paired key and remap check.
3. Trial 15 recorded Ctrl+S followed by Ctrl+B. Ctrl+B toggles the full software keyboard on this build;
   later trial prompts were visible with it open.
4. Trials 22 and 23 ended with the original text. The final A and H keys, respectively, were absent from
   the bench event stream, so the trials could not score swipe motion. The source's permission toast comes
   from the Android “Display over other apps” check. The later read-only check found that permission
   allowed and the configured trackpad trigger set to Left Shift. This does not establish the permission
   state during the interrupted run.

## 12. Guided follow-up batch (2026-11-25)

1. T5 requested the full software keyboard. It opened on the symbols layer. The operator switched it
   to letters before typing `plum`, which passed. Before T6, the harness restored the hardware mode
   and the operator typed `"Hello"` on the physical keyboard.
2. T7 produced `ok. Plum`, T8 produced `plum. Jam` after double Space and T9 produced `abCd`
   after one-shot Shift. The intended behavior occurred after the initial lowercase letter in all three.
   The first-letter autocapitalization discrepancy is in the bench body and still needs a comparison in Pinnote.
3. T11 used printed right ⇧ as Enter. The bench received Enter and showed `a\nB`. The newline worked.
   The trial's overall failure was the initial lowercase `a`.
4. T12 used Ctrl+S once to move left before inserting `x` and produced `axc`. T13 started with
   `red plum`, used Ctrl+N, then typed `x`. The bench recorded `commitText` replacing `plum` with
   `x`, leaving `red x`. This repeated the replacement observed in the earlier Ctrl+N trial.
5. T14 and T15 could not score screen trackpad motion. Their respective final texts were `a` and `fh`.
   The initial `xcd` and the `g` were absent from the corresponding bench key streams.

## 13. Guided overlay gestures (2026-11-25)

1. The signed overlay update installed over 0.3.0 and reported 0.4.0. On the cancellation retry,
   minimizing the start card and tapping the adjacent × logged `button=stop`. The start gate exited
   as cancelled and the recording directory stayed empty. The earlier attempt logged `button=done`
   and made a brief recording before host Ctrl-C.
2. During the scored run, the recording showed the bar being dragged, carrying its position into the
   next prompt, and minimizing into a bubble. The bubble moved and reopened the bar. The operator
   confirmed dragging the bubble onto the bottom × worked. The phone logged Stop and showed the
   end card. The bench reported Body focus through the first trial and received no keys for its text.
3. The operator could read through the panel and reported opaque colored buttons. They preferred
   one QA circle and dismissal by dragging to the bottom ×. Two overlapping voices were heard near
   handback. The second voice's source is open. The host now finishes its spoken line before posting
   the end card, and its overlay log reader survives a terminal Ctrl-C through end-card cleanup.

4. Overlay 0.4.1 installed over 0.4.0. The operator confirmed the translucent colored buttons,
   single draggable QA circle, and one audible end announcement. After moving the bar, the bench
   captured physical `p l u m` and displayed `Plum` in Body. Dropping the bubble on the bottom ×
   logged Stop. The host announced that the phone could be used normally and the device readback
   showed display inversion off.

## 14. Emoji toolbar and picker selectors (2026-11-25)

On the Titan 2 Elite (Android 16, firmware `Titan 2 Elite_V02.00.06`), a side-by-side Stable Debug build of [upstream PR #230](https://github.com/pkb-rocks/plektra/pull/230) at `03c2715f` was selected temporarily over the synthetic HITL typing bench (overlay 0.4.1). The CI APK identified as version 26.09 (26090000), package `rocks.pkb.plektra`. The installed APK's SHA-256 matched the staged [CI artifact](https://github.com/djbclark/plektra-djbclark/actions/runs/45722694177).

| Control | FIRERPA 10.12 hierarchy and resource-ID lookup | Upstream input-flow probe |
| --- | --- | --- |
| `plektra_toolbar_emoji` | Found the button by its ID and tapped it to open the picker. | Found `bar:emoji`. |
| `plektra_emoji_search_toggle` | Found the toggle by its ID and tapped it to show search. | Found `picker:search`. |
| `plektra_emoji_search_field` | Found a focused `EditText` by its ID after opening search. The field was absent from the dump before the toggle. | The probe exposes the search toggle as the action for entering search. |

The upstream runner's plain `adb shell uiautomator dump` of the bench window returned none of the three IME IDs. The FIRERPA hierarchy exposed all three as their surfaces opened. Immediately after the first install, `ime enable` returned “Unknown input method.” The service appeared in `ime list -a -s` before the successful retry. The original keyboard and screen settings were restored, the test IME was disabled, and the end card released the phone. The check ran without recording.

## 15. Guided harness keyboard-mode rollback (2026-11-25)

Verified on the Titan 2 Elite (Android 16, `rocks.pkb.plektra.djb`, overlay 0.4.1, FIRERPA 10.12) against [PR #21](https://github.com/djbclark/plektra-djbclark/pull/21) head `9cd5a91b` in two recorded single-trial runs on the synthetic HITL typing bench (`software_keyboard: shown`):

1. **Normal completion (`--more-coming`):** Pre-run preferences held neither `software_keyboard_mode` nor `software_keyboard_mode_runtime_override` (effective Auto, override absent). Trial 1 switched to `force_virtual` (`override=force_virtual`, IME window shown), passed on `Plum` (42.7 WPM), and exited cleanly (`awake.log`: `release` → `done`). Post-run readback confirmed both preference keys absent (effective Auto, override absent) and no leftover journal or lock files.
2. **Phone-side shade Stop:** Pre-run readback confirmed effective Auto (override absent) and screen defaults (`inversion=0`, `timeout=120000`, `stay=0`, `heads_up=1`). Trial 1 switched to `force_virtual`. Pulling down the notification shade and swiping away `Swipe away to stop testing` stopped the batch (`stopped from the phone`; `awake.log`: `stopped` → `done` with no restore error) and announced normal phone handback. Post-run readback confirmed `software_keyboard_mode_runtime_override` absent (effective Auto), no leftover journal/lock/watcher pid, and all screen settings restored to their starting values.

## 16. Focused gaps recheck: software keyboard layer, autocap, right-Shift/Enter remap, screen trackpad (2026-11-25)

Recorded 10-trial run on Titan 2 Elite (Android 16, `rocks.pkb.plektra.djb` 26.09, overlay 0.4.1, FIRERPA 10.12) with `ScreenTrackpad` / `PlektraInputMethod` debug logcat enabled:

1. **Software keyboard initial layer (T1):** Opened directly on **letters** (confirmed in video frame at `00:00:05.0`), not symbols. `Plum` passed, T2 restored hardware mode automatically, and post-run readback confirmed Auto (`software_keyboard_mode_runtime_override` absent).
2. **Bench initial autocapitalization (T2–T4):** Passed strict case on all three empty-field starts: `Hello` (T2), `Ok. Plum` (T3), `Plum. Jam` after double Space (T4), plus initial `A` in T5. The section 12.2 lowercase-first-letter discrepancy did not reproduce on the bench. (Pinnote T8–T10 returned `input field not found` right after transitioning from the bench, so the Pinnote comparison did not run.)
3. **Printed right ⇧ → Enter mismatch root cause (T5, also explains section 11.2):** `trial-05` received `SHIFT_LEFT` (`code=59, scan=54`) both pre-IME and post-IME (`sendKeyEvent SHIFT_LEFT`), arming Shift and producing `AB` instead of `A\nB`. Live `plektra_prefs.xml` inspection showed why: the installed `key-remap-v2` build (`SettingsManager.getEnabledKeyRemaps`) reads boolean pref `key_remap_swap_shift_right_enter` (absent/off on this phone), whereas `qa/plektra_qa/keys.py` still read the stale v1 JSON pref `hardware_key_remaps` left in `plektra_prefs.xml` and falsely advertised `<Enter>` as right ⇧.
4. **Screen trackpad activation & hold-threshold timing (T6–T7):** Holding left ⇧ (`code=59, scan=42`, `screen_trackpad_trigger_key=shift_left`, `SYSTEM_ALERT_WINDOW=allow`) activated `ScreenTrackpad` five times (`D/ScreenTrackpad: activated sticky=false stepPx=32`) and displayed the floating `⇧ Select` pill (one-shot Shift armed from earlier quick taps of left ⇧, matching section 7.9). During the screen swipe in T6 (`(647, 684) -> (208, 744)`, `dx=-439`, 712 ms), touch-down landed ~252 ms after `SHIFT_LEFT` down (2 ms after the 250 ms hold threshold, while `wm.addView` was attaching), so Android routed the full swipe to `BenchActivity` instead of the trackpad overlay and 0 DPAD events were sent.
## 17. Caption bar, hardware-only Space guard, and `touchPad` swipe routing (2026-11-29)

Verified on Unihertz Titan 2 Elite (Android 16) via `handqa` against isolated `rocks.pkb.plektra.qa` builds (`55709899` and `e50d0c32`):

1. **System IME caption bar setting (`#154` / [PR #261](https://github.com/pkb-rocks/plektra/pull/261)):**
   - The Titan 2 Elite ships with `settings get system hide_ime_caption_bar` = `1` (system-wide hide). Setting `system hide_ime_caption_bar=0` alongside Plektra's `hide_ime_caption_bar=false` exposes Android's real bottom IME caption bar.
   - With the caption bar visible, bottom modifier LEDs stay visible above the caption bar padding (`contentBottom = height - paddingBottom`) while display-corner button contours remain anchored to `ImeChromeLayout.height`.
2. **Hardware-only mode Spacebar-to-Home guard (`#228` / `#248` / [PR #262](https://github.com/pkb-rocks/plektra/pull/262)):**
   - With `persist.sys.space_key_gohome=1` and **Hardware keyboard only** enabled, returning a 1px transparent, non-touchable, `IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS` placeholder input view keeps Android's IME window attached without showing any bar/caption UI or resizing the app viewport.
   - Physical `Space` inside a focused text field commits `" "` cleanly (`hello world`) without triggering Unihertz Space-as-Home, and hardware `Sym` chords (`Sym+h` → `:`) still commit with zero visual SYM picker shown.
3. **Physical keyboard surface (`event4` / `touchPad`) routing in a focused text field (`#190`):**
   - `/dev/input/event4` (`name: "touchPad"`, `deviceId=6`, `INPUT_PROP_DIRECT`, `ABS_MT_POSITION_X 0..1079`, `ABS_MT_POSITION_Y 0..599`) emits raw multitouch `EV_KEY BTN_TOUCH DOWN/UP` + `EV_ABS ABS_MT_POSITION_X/Y` (zero kernel `EV_KEY` arrow/scroll events).
   - **Vertical swipes** (`dy = -99..-497`, `|dx| <= 39`) deliver `onGenericMotionEvent` with `source=0x100008` (`InputDevice.SOURCE_TOUCHPAD`, `deviceId=6`), pointer `x`/`y`, and **`scrollX=0, scrollY=0`** (no `ACTION_SCROLL` / `AXIS_VSCROLL` / `AXIS_HSCROLL`); when Plektra's IME window `DecorView` hook is active, Plektra intercepts those vertical swipes before they reach the app.
   - **Horizontal swipes** (`dx = +715..+987`, `|dy| <= 159`) are intercepted by Unihertz's vendor framework (`A85ShortcutFunction` / `AguiKeyboardShortcut`) and dispatched on finger lift as `KeyEvent(action=ACTION_DOWN/UP, keyCode=404, scanCode=404, deviceId=6, devName="touchPad", source=0x101)` (`InputEventRouter.swipeToDeleteKeyCodes`).
4. **7-PR batch verification (`e50d0c32`, [plektra-test-evidence `batch-7prs-2026-11-29`](https://github.com/frdminc/plektra-test-evidence/releases/tag/batch-7prs-2026-11-29)):**
   - Passed on Titan 2 Elite: `#117` (long-press cycle `E` → `2` → `e`), `#215` (Shift+Space chord clears Shift one-shot → `' hi'`), `#216` (animated swiped suggestion with `animator_duration_scale=1`), `#220` (sentence-start capitalized suggestion `'The'` → `'The cat'`), `#233` (long-field `Ctrl+N`/`Ctrl+U` word nav/select), `#251` (emoji search grid scroll preserved after pick), and `#254` (password-field emoji pick excluded from Recents).

## 18. Android 17 firmware update and `dumpsys input_method` field rename (2026-12-26)

1. Device updated from Android 16 (`Titan 2 Elite_V02.00.06`) to Android 17 (`ro.build.version.release=17`, `ro.build.version.sdk=37`, `ro.build.version.codename=REL`, `ro.build.display.id=Titan 2 Elite_V02.00.09`, `ro.build.version.security_patch=2026-09-05`), verified by `adb shell getprop` on 2026-12-26.
2. `adb shell dumpsys input_method` on Android 17 renamed `mCurId=` to `mCurImeId=` (observed `mCurImeId=rocks.pkb.plektra.djb/rocks.pkb.plektra.inputmethod.PhysicalKeyboardInputMethodService`, `mInputShown=false`). Discovered during handqa staging; fixed upstream in [`frdminc/handqa#19`](https://github.com/frdminc/handqa/pull/19). The archived in-repo `qa/plektra_qa/ledger.py` and `qa/plektra_qa/screen_gate.py` still match `mCurId=`.
3. On 2026-12-29, after the 26.12 update, both `default_input_method` and `mCurImeId` identified Plektra djb while `mInputShown=false`.
