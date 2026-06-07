# turtlebot_manual_hunt stage plan

## Goal

Build a clean runtime path for:

1. receive real TurtleBot topics
2. inject AMCL initial pose automatically
3. show virtual monsters on the camera image
4. drive manually with keyboard
5. attack monsters with a key
6. spawn a fixed random escape goal after the target kill count
7. finish when the robot reaches that escape goal
8. show only a clear screen after escape
9. restart the mission without relaunching
10. request launch shutdown from the keyboard

## Stage 1: clean bringup package

Status: implemented.

Responsibilities:

- start AMCL localization with a provided map
- inject `/initialpose` automatically
- start the virtual monster state publisher
- start the image overlay node
- start HUD output
- provide optional RViz with `start_rviz:=true`
- keep keyboard teleop in a separate terminal
- own the manual hunt configs, monster/escape assets, and RViz config

Deliberately excluded:

- Nav2 planner/controller/bt_navigator
- autonomous monster search/chase logic
- scan/map-based automatic candidate detection
- Gazebo, bag playback, SLAM, wall following

Why:

The immediate target is manual driving plus camera overlay. Autonomous navigation and mission trees add more moving parts than the current goal needs.

Independence boundary:

- no runtime dependency on `lee_robot_description` for manual hunt
- still depends on normal ROS 2 packages such as `nav2_bringup`, `tf2_ros`, `image_transport`, `cv_bridge`, and message packages
- still expects a real map yaml path from `map_yaml`
- current full pipeline expects binary PGM(P5) map images

## Stage 2: manual hunt state node

Status: implemented.

Node:

```text
turtlebot_manual_hunt/manual_hunt_state_node.py -> manual_hunt_state
```

Responsibilities:

- call `/clear_nearest_virtual_obstacle` when an attack request arrives
- track successful kills
- publish `HUNTING`, `TARGET_REACHED`, `ESCAPE_PENDING`, `ESCAPED`
- publish remaining kill count
- call `/spawn_escape_virtual_obstacle` when the target kill count is reached
- poll `/check_escape_reached`
- publish zero `/cmd_vel` burst after `ESCAPED`
- expose `/manual_hunt/reset_mission`

Public interface:

```text
service: /manual_hunt/attack
service: /manual_hunt/reset_mission
publish: /manual_hunt/status
publish: /manual_hunt/progress
publish: /manual_hunt/kill_count
publish: /manual_hunt/remaining
client: /clear_nearest_virtual_obstacle
client: /spawn_escape_virtual_obstacle
client: /reset_escape_virtual_obstacle
client: /reset_virtual_obstacles
client: /check_escape_reached
```

## Stage 3: dedicated keyboard node

Status: implemented.

Node:

```text
turtlebot_manual_hunt/manual_hunt_keyboard_node.py -> manual_hunt_keyboard
```

Expected flow:

```text
f key -> /manual_hunt/attack -> manual_hunt_state -> /clear_nearest_virtual_obstacle
```

This keeps attack accounting in one place. Direct calls to `/clear_nearest_virtual_obstacle` remove a monster but do not increment `kill_count`.

Current key behavior:

```text
w/a/s/d/x: movement
f: attack
r: angular speed up while hunting, restart after ESCAPED
q: request /manual_hunt/shutdown_game
Ctrl+C: quit keyboard only
```

## Stage 3.5: image HUD and clear screen

Status: implemented.

Node:

```text
turtlebot_manual_hunt/image_hud_node.py -> image_hud
```

Flow:

```text
/image_monster_base + /manual_hunt/progress -> /image_monster
```

The HUD draws:

```text
Kills: killed / target
Left: remaining
Status: HUNTING, TARGET_REACHED, ESCAPE_PENDING, ESCAPED
```

After `ESCAPED`, `/image_monster` no longer passes through the camera image. It publishes a full-screen `MISSION CLEAR` image instead.

## Stage 3.6: idle sprite frame sequence

Status: implemented.

Default asset path:

```text
assets/monster_idle/monster_000.png
assets/monster_idle/monster_001.png
...
```

Current scope:

- one idle animation sequence
- selected by `sprite_sequence_enabled`, `sprite_sequence_dir`, `sprite_sequence_pattern`, `sprite_sequence_fps`
- state-specific animations are intentionally postponed

Future animation states:

```text
idle
near
attackable
hit
dead
```

## Stage 4: escape goal

Status: implemented.

When `target_kill_count` is reached:

- if `escape_enabled=false`: publish `TARGET_REACHED` and do nothing else
- if `escape_enabled=true`: call `/spawn_escape_virtual_obstacle`
- `virtual_dynamic_obstacles` samples one fixed random free-space position from the same map-valid-position rule used by monsters
- the state topic publishes the escape target as `type: escape`
- `monster_image_overlay` draws the escape target with `assets/escape_portal.png` instead of the monster sprite
- `manual_hunt_state` polls `/check_escape_reached` and publishes `ESCAPED` after the robot enters the goal radius
- `manual_hunt_state` exposes `/manual_hunt/reset_mission` for restart without relaunching RViz/AMCL

Public escape services:

```text
/spawn_escape_virtual_obstacle
/reset_escape_virtual_obstacle
/check_escape_reached
```

## Stage 5: restart and shutdown workflow

Status: implemented.

After `ESCAPED`:

```text
r -> /manual_hunt/reset_mission
q -> /manual_hunt/shutdown_game
```

`reset_mission` resets mission state, removes the escape goal, respawns monsters, and returns the HUD to normal camera mode.

`shutdown_game` sends `SIGINT` to the launch parent process. If RViz2 was started with `start_rviz:=true`, it will be shut down together with the launch process.

## Stage 6: optional future escape navigation

Current escape is manual: the user still drives the robot. A later stage may add Nav2 goal dispatch after hunting is complete, but Nav2 planner/controller should stay optional for this manual hunt runtime.
