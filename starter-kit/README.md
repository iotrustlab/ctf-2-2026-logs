# Starter kit

What the teams found in their workspace at the start of each match, and the rules they could read on the
workstation (`/opt/match.md` and `/opt/surfaces.md`).

- [day1/](day1/): 30 November. Blue: watchdog, defense kit, sensor viewer. Red: `attack.py` and the spoofer.
- [day2/](day2/): 2 December. Adds `blue/tune.py` (EKF tuning before arming) and `blue/abort.py` (the one-way
  navigation abort), and updates the watchdog and the attack tool for the delivery mission.

To see what a team changed, compare its seat folder with the kit for that day, for example:

```
diff -ru starter-kit/day2/blue matches/match-6_blue-team4_red-team3/blue-team4/blue
```
