# Put Loupe v0.1.1 on your Mac

For a Mac that already has a Friday folder with its own changes (`~/Projects/friday`, the email+text feature).
On a new Mac, do steps 1 and 2, then run `./install_loupe.sh` inside the unzipped folder.

## 1. Unzip

Copy `loupe-v0.1.1.zip` to Downloads, quit any running Friday session, then:

    cd ~/Downloads && unzip -q loupe-v0.1.1.zip

## 2. KiCad 9

`brew install --cask kicad` now installs KiCad 10, and Loupe has only been tested with KiCad 9. Install 9.0.8 (1.5 GB)
from KiCad's own download server:

    curl -fL -o ~/Downloads/kicad9.dmg https://downloads.kicad.org/kicad/macos/explore/stable/download/kicad-unified-universal-9.0.8.dmg
    open ~/Downloads/kicad9.dmg        # drag the KiCad folder to Applications
    /Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli version      # should print 9.0.8

If KiCad 10 is already there, rename its folder in Applications first. Without KiCad everything works except drawing
schematics in KiCad and designing circuit boards.

## 3. Merge, keeping your email+text feature

    python3 ~/Downloads/loupe/tools/merge_into_mac.py ~/Projects/friday

It copies your whole folder to `~/Projects/friday-backup-<time>` first, runs your tests, merges, then runs all the
tests. If something fails that passed before, it puts your folder back and says why. If it lists files under "both
kept, please read", both versions of some lines are in there: open them and keep the right ones.

To go back by hand at any time:

    mv ~/Projects/friday ~/Projects/friday-new
    cp -Rp ~/Projects/friday-backup-<time> ~/Projects/friday

## 4. Install

Plug in the iPhone, unlocked, then:

    cd ~/Projects/friday && ./install_loupe.sh

It asks about the Xcode sign-in and the two phone steps as it goes. Then:

    ./start.sh                                  # accept the channel prompt
    open http://localhost:8767/pair             # scan this with the phone

Loupe's own email tool, `friday-mail`, reads the draft back and asks before every send. If you only want your sender:

    claude mcp remove friday-mail -s user

## 5. Check it

`PRESSURE_TEST.md` lists what passed on the build machine and what only you can test with the glasses and phone.
