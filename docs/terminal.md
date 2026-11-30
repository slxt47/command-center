# Terminal

Seite **Terminal** (Recht „Server-Terminal“, ⚠ kritisch): echte Shell auf dem Server. Jeder Tab ist eine tmux-Sitzung
(`tmux -L cc`), die weiterläuft, bis man den Tab schließt oder `exit` tippt – auch wenn der Browser zu ist oder das
Command Center neu startet. Wer nicht Superadmin ist, bekommt die Shell als eigener Linux-Benutzer ohne `sudo`/`su`
(siehe [Rechte](rechte.md)).

## Tastenleiste

Am Handy/Tablet immer sichtbar, am PC über „Tasten“: klebrige Modifikatoren (Strg, Shift, Alt – einmal tippen = einmal,
zweimal = dauerhaft), Esc, Tab, Pfeile, Pos1/Ende, F1–F12, feste Kombinationen (Strg+C, Strg+D, Strg+R, Strg+U …) und
Sonderzeichen.

## Kopieren und Einfügen

| Wo | Kopieren | Einfügen |
|---|---|---|
| PC | Text markieren + Strg+C (bzw. Strg+Shift+C), Knopf „Kopieren“ | Strg+V, Strg+Shift+V, ⌘V |
| iPhone/iPad | Text markieren → „Kopieren“, Knopf „Kopieren“ | Knopf **Einfügen** in der Tastenleiste (3.17.0) |

### Einfügen auf iPhone und iPad (3.17.0)

**Warum ging das nicht?** Die Eingabe läuft über ein unsichtbares Textfeld außerhalb des sichtbaren Bereichs
(nötig für Bildschirmtastatur und IME). iOS Safari bietet „Einfügen“ nur im Bearbeiten-Menü eines Eingabefelds an, das
man lange drückt – die Terminal-Ausgabe ist aber kein Eingabefeld, langes Drücken zeigt nur „Kopieren“. Es kommt also
nie ein `paste`-Ereignis an; die Zwischenablage darf eine Seite nur innerhalb einer Tipp-Geste lesen.

**Lösung:** Auf Touch-Geräten (`pointer: coarse`, bzw. Touch ohne Hover) steht ganz links in der Tastenleiste der Knopf
**Einfügen**:

1. Antippen ruft `navigator.clipboard.readText()` direkt in der Tipp-Geste auf. iOS zeigt eine kleine Blase
   „Einfügen“ – antippen, der Text geht ins Terminal.
2. Lehnt der Browser ab (Blase weggetippt, kein HTTPS, ältere Browser, Firefox auf Android), öffnet sich ein **Blatt mit
   Textfeld**: lange hineintippen → „Einfügen“ → **Senden**. „Abbrechen“ sendet nichts.

**Mehrzeiliger Text:** Zeilenenden werden zu `\r` (wie eine Enter-Taste). Hat die Shell *Bracketed Paste* eingeschaltet
(`ESC[?2004h` – bash ≥ 4.4, zsh, vim tun das), wird der Text als `ESC[200~ … ESC[201~` geschickt: die Shell nimmt ihn
als einen Block und führt erst nach ⏎ etwas aus. Start-/Endmarken, die im eingefügten Text selbst stehen, werden
entfernt, damit der Text den Block nicht „verlassen“ kann. Gleiches gilt für Strg+V am PC.

Am PC ändert sich nichts: Der Knopf ist dort unsichtbar, Strg/⌘+V arbeitet wie bisher. Einfügen in andere Felder auf
der Terminal-Seite (Tab-Name, Einfügen-Blatt) bleibt in diesem Feld und geht nicht ans Terminal.

Getestet mit Playwright (WebKit mit iPhone-15-Profil, Chromium am PC); die echte iOS-Zwischenablage-Blase lässt sich
automatisiert nicht auslösen – dort ersetzt der Test `navigator.clipboard.readText`.
