Demo scenes. Start the screen recorder, then type ONE command. Each scene starts and stops everything itself.
Use a big font, terminal about 100 columns wide. Every scene was run once end to end (2026-12-15).
  Scene 1, no protection, plain relay, drone crashes (about 30 s):
      cd ~/mavshield && scripts/demo/scene1_no_protection.sh
  Scene 2, QNX gateway blocks the disarm + QNX tools in the VM (about 70 s):
      cd ~/mavshield && scripts/demo/scene2_qnx_blocked.sh
  Scene 3, detector frozen, watchdog restarts it (about 50 s):
      cd ~/mavshield && scripts/demo/scene3_watchdog.sh
If something hangs: scripts/demo/stop_all.sh (VM stays running). Ctrl+C in a scene also cleans up.
Notes: wait about 30 s between scenes 2 and 3 (operator role rule); the VM must be running (scenes start it if not).
Scene 2: slog2info also shows older lines of earlier runs; the new ones are the last 5.
Scene 3 ends when LAND is acknowledged, not on "flight complete".
