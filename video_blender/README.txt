MAVShield-RT video (2:58). Blender 5.3 + Piper voice. Big files are not in git. 
1. YOUR CLIPS: put 3 screen recordings in clips/ named
     01_no_protection.webm  slot 1:20-1:47 (27 s)
     02_qnx_blocked.webm     slot 1:47-2:14 (27 s)
     03_watchdog.webm        slot 2:14-2:40 (26 s)
   Any size or frame rate: assemble.py makes them 24 fps, 1280x720 (black bars) and drops their
   sound. A clip longer than its slot is sped up to fit (CLIP: caption shows the factor); a shorter one gives
   a warning and black at the end. Voice: change VOICE in make_audio.sh, run it, run assemble.py.
   Optional captions.txt: one line per clip, shown at the bottom.
2. Steps (from this folder):
     blender -b --python build_scene.py     -> scene.blend + out/intro.mp4 (parts 1-5, about 6 min)
     ./make_audio.sh                        -> audio/scene01..09.wav + their lengths (voice: AUDIO_NOTES.md)
     blender -b --python assemble.py        -> out/final.mp4 (about 1.5 min); read the WARNING lines
   Edit the voice in narration.txt (one paragraph per part 2..9), then run make_audio.sh again.
3. EDIT IN THE GUI: blender scene.blend (after step 2.1). Camera markers switch the 4 cameras;
   keyframes are in the Timeline/Dope Sheet. Change the script, not scene.blend, if you want to
   keep the changes (build_scene.py overwrites it). A quick look at one frame:
     blender -b --python build_scene.py -- --still 949     (writes out/still_0949.png)
   The sequencer project can be opened too: blender -b --python assemble.py -- --save (out/assemble.blend).
4. Check by ear before publishing: the voice was never listened to by the assistant. Credit: AUDIO_NOTES.md.
