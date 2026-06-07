# Configuration Reference

## 설정 우선순위

대부분의 값은 다음 순서로 결정됩니다.

```text
1. launch 인자로 넘긴 값
2. launch 파일 내부 기본값
3. YAML config 값
4. Python 코드 fallback 기본값
```

예를 들어 `map_yaml`은 launch 인자로 넘기면 `real_virtual_obstacles.yaml`과 `real_monster_image_overlay.yaml` 안의 `map_yaml`보다 우선합니다.

## `launch/real_manual_hunt_demo.launch.py`

전체 수동 사냥 런타임의 main entrypoint입니다.

### 기본/공통 인자

| 인자 | 기본값 | 의미 | 영향 |
| --- | --- | --- | --- |
| `map_yaml` | `''` | AMCL과 map filter에 사용할 지도 | 맵, AMCL, monster/escape spawn 가능 영역, occlusion 판단이 모두 바뀜 |
| `use_sim_time` | `false` | ROS sim time 사용 여부 | 실 TurtleBot은 보통 `false` |
| `autostart` | `true` | Nav2 localization lifecycle 자동 활성화 | `false`면 AMCL/map_server를 직접 activate해야 할 수 있음 |
| `manual_hunt_config_file` | package `config/manual_hunt.yaml` | 카운트, HUD, 키보드 기본 설정 | state/HUD 노드 파라미터 기본값 |

### 초기 위치 자동 주입 인자

| 인자 | 기본값 | 의미 | 영향 |
| --- | --- | --- | --- |
| `auto_initial_pose` | `true` | `/initialpose` 자동 발행 여부 | false면 RViz 2D Pose Estimate 필요 |
| `initial_pose_topic` | `/initialpose` | AMCL 초기 위치 토픽 | 보통 변경 불필요 |
| `initial_pose_frame` | `map` | 초기 위치 frame | map 기준 |
| `initial_pose_robot_frame` | `base_scan` | TF 확인용 로봇 frame | TF 확인/재발행 판단에 사용 |
| `initial_pose_x` | `0.0` | 시작 x 좌표 | map마다 수정 필요 |
| `initial_pose_y` | `0.0` | 시작 y 좌표 | map마다 수정 필요 |
| `initial_pose_yaw` | `0.0` | 시작 yaw(rad) | map마다 수정 필요 |
| `initial_pose_publish_delay_sec` | `1.0` | 첫 발행 전 대기 | AMCL 시작 대기 |
| `initial_pose_publish_period_sec` | `0.5` | 반복 발행 간격 | AMCL 수신 안정화 |
| `initial_pose_repeat_count` | `20` | 반복 발행 횟수 | 총 약 10초 반복 발행 |
| `initial_pose_stop_when_tf_available` | `false` | map->robot TF가 이미 있으면 중단할지 | 기본은 실제 시작 pose를 강제 주입 |
| `initial_pose_wait_for_subscriber` | `true` | `/initialpose` subscriber 대기 여부 | AMCL 활성화 전 발행 손실 완화 |
| `initial_pose_min_subscriber_count` | `1` | 필요한 subscriber 수 | 보통 AMCL 1개 |
| `initial_pose_subscriber_wait_timeout_sec` | `30.0` | subscriber 대기 최대 시간 | 초과하면 경고 후 발행 |
| `initial_pose_republish_on_parameter_update` | `true` | x/y/yaw 변경 시 재발행 | 런타임 pose 조정 가능 |
| `initial_pose_parameter_update_delay_sec` | `0.5` | parameter 변경 후 재발행 지연 | x/y/yaw 연속 변경 시 중간값 발행 완화 |
| `initial_pose_republish_service_name` | `/manual_hunt/republish_initial_pose` | 현재 pose 재발행 서비스 | 수동 재주입용 |

### 사냥 진행 인자

| 인자 | 기본값 | 의미 | 영향 |
| --- | --- | --- | --- |
| `target_kill_count` | `3` | 목표 처치 수 | 성공 공격이 이 수에 도달하면 escape 단계 |
| `spawned_monster_count` | `3` | 동시에 유지할 가상 몬스터 수 | 지도 위 몬스터 밀도 |
| `public_attack_service_name` | `/manual_hunt/attack` | 키보드/외부가 호출할 공격 서비스 | 카운트를 거치려면 이 서비스를 써야 함 |
| `clear_service_name` | `/clear_nearest_virtual_obstacle` | 실제 몬스터 제거 서비스 | `virtual_dynamic_obstacles`가 제공 |
| `hunt_status_topic` | `/manual_hunt/status` | 상태 문자열 토픽 | `HUNTING`, `TARGET_REACHED`, `ESCAPE_PENDING`, `ESCAPED` |
| `hunt_progress_topic` | `/manual_hunt/progress` | JSON 진행도 토픽 | HUD가 이 값을 읽음 |
| `kill_count_topic` | `/manual_hunt/kill_count` | 잡은 수 | `std_msgs/Int32` |
| `remaining_topic` | `/manual_hunt/remaining` | 남은 수 | `std_msgs/Int32` |
| `escape_enabled` | `true` | 목표 달성 후 escape 사용 여부 | true면 목표 달성 후 탈출 위치 생성 |
| `spawn_escape_service_name` | `/spawn_escape_virtual_obstacle` | 탈출 위치 생성 서비스 | 목표 처치 수 달성 시 호출 |
| `reset_escape_service_name` | `/reset_escape_virtual_obstacle` | 탈출 위치 제거 서비스 | 디버깅/재시작용 |
| `check_escape_service_name` | `/check_escape_reached` | 탈출 위치 도착 확인 서비스 | 도착 시 `ESCAPED` |

### 카메라/이미지/종료 인자

| 인자 | 기본값 | 의미 | 영향 |
| --- | --- | --- | --- |
| `image_topic` | `/image_raw` | raw 이미지 입력 | `use_compressed_image:=false`일 때 overlay 입력 |
| `compressed_image_topic` | `/image_repub/compressed` | compressed 이미지 입력 | `use_compressed_image:=true`일 때 republish 입력 |
| `raw_image_topic` | `/image_repub/raw` | compressed를 raw로 바꾼 결과 | overlay가 이 토픽을 읽음 |
| `use_compressed_image` | `true` | compressed 입력 사용 여부 | true면 `image_transport republish` 실행 |
| `camera_info_topic` | `/camera_info` | 카메라 intrinsic 정보 | 정확한 투영에 필요 |
| `camera_frame` | `camera` | 이미지 frame | TF에서 이 frame으로 투영 |
| `scan_frame` | `base_scan` | 로봇 기준 frame | 몬스터 공격 판정과 spawn TF 기준 |
| `monster_state_topic` | `/virtual_monster_states` | 몬스터/탈출 상태 JSON | overlay 입력 |
| `base_overlay_topic` | `/image_monster_base` | 몬스터/탈출만 합성한 이미지 | HUD 입력 |
| `final_image_topic` | `/image_monster` | HUD까지 그린 최종 이미지 | rqt/RViz에서 보는 기본 이미지 |
| `show_hud` | `true` | 이미지 HUD 사용 여부 | false면 `/image_monster_base`만 확인 |
| `enable_keyboard_shutdown_game` | `true` | `q` launch 종료 서비스 활성화 | false면 `/manual_hunt/shutdown_game` 노드 미실행 |
| `shutdown_game_service_name` | `/manual_hunt/shutdown_game` | launch 종료 요청 서비스 이름 | keyboard 설정과 맞아야 함 |
| `shutdown_game_delay_sec` | `0.25` | 종료 signal 전송 지연 | service 응답 반환 후 launch 종료 |

### 카메라 정적 TF 인자

| 인자 | 기본값 | 의미 |
| --- | --- | --- |
| `publish_static_camera_tf` | `true` | base_scan -> camera 정적 TF 발행 여부 |
| `camera_tf_parent_frame` | `base_scan` | 부모 frame |
| `camera_tf_child_frame` | `camera` | 자식 frame |
| `camera_tf_x` | `0.08` | x 위치 |
| `camera_tf_y` | `0.00` | y 위치 |
| `camera_tf_z` | `0.10` | z 위치 |
| `camera_tf_roll` | `0.0` | roll |
| `camera_tf_pitch` | `0.0` | pitch |
| `camera_tf_yaw` | `0.0` | yaw |

실제 로봇이 정확한 camera TF를 이미 발행한다면 `publish_static_camera_tf:=false`가 더 맞습니다.

### overlay/debug/RViz 인자

| 인자 | 기본값 | 의미 | 영향 |
| --- | --- | --- | --- |
| `virtual_monster_config_file` | package `config/real_virtual_obstacles.yaml` | 몬스터 생성/공격 설정 | spawn, clear rule 변경 |
| `image_overlay_config_file` | package `config/real_monster_image_overlay.yaml` | 이미지 투영/스프라이트 설정 | 몬스터/출구 표시 방식 변경 |
| `debug_skip_reasons` | `true` | overlay skip 이유 로그 | 몬스터가 안 보일 때 유용, 로그 증가 |
| `debug_overlay_summary` | `false` | overlay 요약 로그 | 켜면 로그가 많아질 수 있음 |
| `occlusion_enabled` | `true` | 벽 뒤 오브젝트 숨김 | map 기반 가림 처리 |
| `unknown_is_blocked` | `true` | unknown cell을 막힌 공간으로 볼지 | true면 unknown 영역 뒤 오브젝트가 덜 보임 |
| `ground_anchor_fallback_to_center` | `true` | ground anchor 실패 시 center anchor fallback | 가까운 오브젝트 표시 안정성 |
| `clamp_sprite_to_screen` | `true` | sprite를 화면 안으로 clamp | 화면 밖으로 크게 튀는 현상 완화 |
| `start_rviz` | `false` | RViz2 실행 여부 | 기본 플레이는 rqt_image_view 사용, 디버깅할 때 true |
| `rviz_config` | package `rviz/manual_hunt.rviz` | RViz 설정 파일 | 표시 토픽/패널 구성 |

## `config/manual_hunt.yaml`

수동 조작, 카운트, HUD, 종료 관련 설정입니다.

### `manual_hunt_state`

| 옵션 | 기본값 | 의미 | 영향 |
| --- | --- | --- | --- |
| `target_kill_count` | `3` | 목표 처치 수 | launch의 `target_kill_count`가 우선 |
| `public_attack_service_name` | `/manual_hunt/attack` | 카운트용 공격 서비스 | 키보드가 호출 |
| `clear_service_name` | `/clear_nearest_virtual_obstacle` | 실제 몬스터 제거 서비스 | 성공하면 kill_count 증가 |
| `spawn_escape_service_name` | `/spawn_escape_virtual_obstacle` | 탈출 위치 생성 서비스 | 목표 달성 시 호출 |
| `reset_escape_service_name` | `/reset_escape_virtual_obstacle` | 탈출 위치 제거 서비스 | 미션 재시작 시 호출 |
| `reset_monsters_service_name` | `/reset_virtual_obstacles` | 몬스터 재스폰 서비스 | 미션 재시작 시 호출 |
| `check_escape_service_name` | `/check_escape_reached` | 탈출 위치 도착 확인 서비스 | manual state가 주기적으로 호출 |
| `reset_mission_service_name` | `/manual_hunt/reset_mission` | 미션 재시작 서비스 | 키보드 `r`이 호출 |
| `status_topic` | `/manual_hunt/status` | 상태 발행 | 문자열 |
| `progress_topic` | `/manual_hunt/progress` | 진행도 JSON 발행 | HUD 입력 |
| `kill_count_topic` | `/manual_hunt/kill_count` | 잡은 수 발행 | Int32 |
| `remaining_topic` | `/manual_hunt/remaining` | 남은 수 발행 | Int32 |
| `escape_enabled` | `true` | 탈출 상태 사용 여부 | true면 목표 달성 시 탈출 위치 생성 |
| `escape_state` | `ESCAPE_PENDING` | 탈출 대기 상태 이름 | 탈출 위치가 활성화된 상태 |
| `escaped_state` | `ESCAPED` | 탈출 완료 상태 이름 | 로봇이 탈출 위치에 도착하면 사용 |
| `target_reached_state` | `TARGET_REACHED` | 목표 달성 상태 이름 | escape 비활성 시 사용 |
| `hunting_state` | `HUNTING` | 진행 중 상태 이름 | 기본 상태 |
| `allow_attacks_after_target` | `false` | 목표 달성 후 추가 공격 허용 | false면 더 이상 카운트하지 않음 |
| `service_wait_timeout_sec` | `0.2` | 서비스 대기 시간 | 서비스가 없을 때 빨리 실패 |
| `attack_call_timeout_sec` | `2.0` | clear 호출 완료 대기 시간 | 오래 걸리는 공격 방지 |
| `escape_call_timeout_sec` | `1.0` | escape 서비스 응답 대기 시간 | spawn/check 지연 방지 |
| `reset_call_timeout_sec` | `3.0` | reset 서비스 응답 대기 시간 | 몬스터 재스폰이 느린 맵 대비 |
| `escape_poll_rate_hz` | `2.0` | escape 도착 확인 주기 | 도착 상태 갱신 속도 |
| `publish_rate_hz` | `2.0` | 진행도 반복 발행 주기 | HUD 갱신/상태 관찰 |
| `cmd_vel_topic` | `/cmd_vel` | 탈출 완료 시 정지 명령 토픽 | TurtleBot 기본 주행 명령 |
| `stop_robot_on_escaped` | `true` | `ESCAPED` 진입 시 zero Twist 발행 | true면 로봇을 멈춤 |
| `stop_cmd_vel_publish_count` | `8` | zero Twist 반복 발행 횟수 | 일회성 누락 방지 |
| `stop_cmd_vel_publish_period_sec` | `0.1` | zero Twist 반복 간격 | 짧을수록 빠르게 정지 반복 |

### `manual_hunt_image_hud`

| 옵션 | 기본값 | 의미 | 영향 |
| --- | --- | --- | --- |
| `image_topic` | `/image_monster_base` | HUD 입력 이미지 | monster overlay 결과 |
| `output_topic` | `/image_monster` | HUD 출력 이미지 | rqt/RViz 기본 표시 |
| `progress_topic` | `/manual_hunt/progress` | 진행도 입력 | 카운트 텍스트 갱신 |
| `target_kill_count` | `3` | 초기 목표 수 | progress 수신 전 표시값 |
| `font_scale` | `0.48` | 글자 크기 | 클수록 HUD 글씨 커짐 |
| `font_thickness` | `1` | 글자 두께 | 클수록 두꺼움 |
| `margin_px` | `10` | 박스 여백 | HUD 박스 크기 |
| `line_gap_px` | `6` | 줄 간격 | HUD 줄 간격 |
| `box_alpha` | `0.52` | HUD 박스 투명도 | 0이면 투명, 1이면 불투명 |
| `anchor` | `top_left` | HUD 위치 | 현재 top_left 중심 |
| `show_status` | `true` | status 표시 | HUNTING/ESCAPED 등 |
| `clear_screen_enabled` | `true` | ESCAPED 시 클리어 화면 사용 | true면 카메라 화면 대신 클리어 화면 |
| `clear_screen_status` | `ESCAPED` | 클리어 화면 전환 상태 | 이 상태가 오면 전체 화면 전환 |
| `clear_screen_title` | `MISSION CLEAR` | 클리어 화면 제목 | 큰 글씨 |
| `clear_screen_subtitle` | `ESCAPED` | 클리어 화면 부제 | 중간 글씨 |
| `clear_screen_message` | `Press r to restart mission or q to close game.` | 하단 안내 문구 | r/q 동작 안내 |
| `clear_screen_show_stats` | `true` | 처치 통계 표시 | kills/target 표시 |
| `clear_screen_font_scale` | `1.0` | 클리어 화면 글자 크기 | 큰 화면용 |
| `clear_screen_font_thickness` | `2` | 클리어 화면 글자 두께 | 두꺼운 글씨 |
| `clear_screen_bg_b/g/r` | `0/0/0` | 클리어 화면 배경색 | 기본 검정 |

### `manual_hunt_keyboard`

| 옵션 | 기본값 | 의미 | 영향 |
| --- | --- | --- | --- |
| `cmd_vel_topic` | `/cmd_vel` | 이동 명령 토픽 | TurtleBot 기본 |
| `attack_service_name` | `/manual_hunt/attack` | 공격 요청 서비스 | 카운트 증가 경로 |
| `reset_mission_service_name` | `/manual_hunt/reset_mission` | 미션 재시작 서비스 | ESCAPED 이후 r 키 |
| `shutdown_game_service_name` | `/manual_hunt/shutdown_game` | launch 종료 요청 서비스 | q 키 |
| `shutdown_game_on_q` | `true` | q 입력 시 launch 종료 요청 여부 | false면 키보드만 종료 |
| `shutdown_call_timeout_sec` | `1.0` | 종료 요청 서비스 응답 대기 시간 | timeout이면 키보드만 종료 |
| `linear_speed` | `0.18` | 기본 선속도 | w/x |
| `angular_speed` | `0.8` | 기본 각속도 | a/d |
| `linear_step` | `0.02` | 선속도 증감 단위 | e/c |
| `angular_step` | `0.1` | 각속도 증감 단위 | r/v |
| `stop_before_attack` | `true` | 공격 전 정지 명령 발행 | 공격 중 움직임 완화 |
| `service_wait_timeout_sec` | `0.2` | 서비스 대기 시간 | attack/reset/shutdown service 대기 |
| `status_topic` | `/manual_hunt/status` | 상태 구독 토픽 | ESCAPED 감지 |
| `disable_after_escaped` | `true` | 탈출 완료 후 이동 입력 차단 | true면 이동/공격은 막고 r/q/s/space만 처리 |
| `escaped_state` | `ESCAPED` | 완료 상태 이름 | 이 상태에서 r은 restart |

### `auto_initial_pose`

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `enabled` | `true` | 자동 초기 위치 발행 활성화 |
| `initial_pose_topic` | `/initialpose` | 발행 토픽 |
| `frame_id` | `map` | pose frame |
| `robot_frame` | `base_scan` | TF 확인용 로봇 frame |
| `x` | `0.0` | 초기 x |
| `y` | `0.0` | 초기 y |
| `yaw` | `0.0` | 초기 yaw(rad) |
| `publish_delay_sec` | `1.0` | 첫 발행 지연 |
| `publish_period_sec` | `0.5` | 반복 발행 간격 |
| `repeat_count` | `20` | 반복 횟수 |
| `wait_for_subscriber` | `true` | subscriber 대기 |
| `min_subscriber_count` | `1` | 필요한 subscriber 수 |
| `subscriber_wait_timeout_sec` | `30.0` | subscriber 대기 timeout |
| `stop_when_tf_available` | `false` | TF 있으면 중단할지 |
| `republish_on_parameter_update` | `true` | x/y/yaw 변경 시 재발행 |
| `parameter_update_delay_sec` | `0.5` | parameter 변경 후 재발행 지연 |
| `republish_service_name` | `/manual_hunt/republish_initial_pose` | 수동 재발행 서비스 |
| `covariance_x` | `0.25` | 초기 pose covariance x |
| `covariance_y` | `0.25` | 초기 pose covariance y |
| `covariance_yaw` | `0.06853891945200942` | 초기 pose covariance yaw |

### `manual_hunt_shutdown_game`

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `service_name` | `/manual_hunt/shutdown_game` | 종료 요청 서비스 |
| `enabled` | `true` | false면 종료 요청 거부 |
| `shutdown_delay_sec` | `0.25` | service response 후 signal 지연 |
| `target_parent_pid` | `0` | 0이면 자동으로 부모 launch PID 사용 |
| `signal_name` | `SIGINT` | launch에 보낼 signal |

## `config/real_virtual_obstacles.yaml`

몬스터 생성, 탈출 위치 생성, 공격 판정 관련 설정입니다.

### `map_filter`

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `enabled` | `true` | map 기반 free-space 필터 사용 |
| `map_yaml` | `''` | fallback map 경로. 실제 실행은 launch `map_yaml` 권장 |
| `unknown_is_blocked` | `true` | unknown cell을 막힌 공간으로 취급 |
| `scan_occlusion_enabled` | `true` | virtual scan/occlusion 검사 사용 |
| `occlusion_check_step` | `0.04` | line-of-sight 검사 간격 |

주의: 현재 `virtual_dynamic_obstacles`의 map reader는 binary PGM `P5`를 요구합니다.

### `random_spawn`

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `enabled` | `true` | random spawn 사용 |
| `target_count` | `3` | 동시에 유지할 몬스터 수. launch `spawned_monster_count`가 우선 |
| `respawn_delay` | `0.0` | 제거 후 재스폰 지연 |
| `radius_min` / `radius_max` | `0.25` / `0.35` | 몬스터 반경 범위 |
| `speed_min` / `speed_max` | `0.08` / `0.18` | 몬스터 이동 속도 범위 |
| `wall_clearance` | `0.30` | 벽과 최소 거리 |
| `robot_spawn_clearance` | `1.20` | 로봇과 spawn 최소 거리 |
| `monster_clearance` | `0.70` | 몬스터끼리 최소 거리 |
| `target_min_distance` / `target_max_distance` | `0.80` / `2.00` | 이동 목표 거리 범위 |
| `path_check_step` | `0.05` | 이동 경로 벽 통과 검사 간격 |
| `max_spawn_attempts` | `400` | spawn 시도 횟수 |
| `max_target_attempts` | `150` | 이동 목표 샘플링 시도 횟수 |
| `require_robot_tf_for_spawn` | `true` | 로봇 TF 확인 후 spawn | 실 로봇에서 권장 |

### `escape_goal`

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `enabled` | `true` | 탈출 위치 사용 |
| `spawn_service_name` | `/spawn_escape_virtual_obstacle` | 탈출 위치 생성 서비스 |
| `reset_service_name` | `/reset_escape_virtual_obstacle` | 탈출 위치 제거 서비스 |
| `check_service_name` | `/check_escape_reached` | 탈출 위치 도착 확인 서비스 |
| `radius` | `0.30` | 탈출 위치 가상 반경 |
| `height` | `0.60` | overlay 크기 계산용 가상 높이 |
| `wall_clearance` | `0.30` | 벽과 최소 거리 |
| `robot_spawn_clearance` | `1.20` | 로봇과 spawn 최소 거리 |
| `object_clearance` | `0.80` | 몬스터/다른 오브젝트와 최소 거리 |
| `reach_margin` | `0.12` | 도착 판정 여유 |
| `max_spawn_attempts` | `400` | spawn 시도 횟수 |
| `clear_existing_on_spawn` | `true` | 새 탈출 위치 생성 전 기존 탈출 위치 제거 |

### `clear_rule`

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `enabled` | `true` | 공격/제거 서비스 활성화 |
| `service_name` | `/clear_nearest_virtual_obstacle` | 실제 제거 서비스 |
| `attack_mode` | `range` | 공격 판정 방식. 기본은 거리 기반 |
| `robot_radius` | `0.18` | contact 모드에서 로봇 반경 |
| `attack_margin` | `0.12` | contact 모드 surface gap 여유 |
| `attack_range` | `1.50` | range 모드 중심 거리 기준 최대 공격 거리 |
| `attack_fov_deg` | `100.0` | 전방 공격 FOV |
| `attack_cooldown` | `0.3` | 공격 쿨다운 |

`range` 모드는 중심 거리 기준입니다. `contact` 모드는 `robot_radius + monster_radius + attack_margin` 수준까지 가까워져야 하므로 훨씬 빡빡합니다.

## `config/real_monster_image_overlay.yaml`

카메라 이미지 위에 몬스터/탈출 sprite를 합성하는 설정입니다.

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `image_topic` | `/image_raw` | 기본 이미지 입력. launch에서 override됨 |
| `camera_info_topic` | `/camera_info` | camera info 입력 |
| `state_topic` | `/virtual_monster_states` | 몬스터/탈출 상태 입력 |
| `output_topic` | `/image_monster_base` | 합성 이미지 출력 |
| `camera_frame` | `camera` | 카메라 frame |
| `projection_model` | `x_forward` | 카메라 좌표 투영 모델 |
| `fallback_horizontal_fov_deg` | `60.0` | camera_info 없을 때 fallback FOV |
| `min_depth` | `0.08` | 표시 최소 depth |
| `max_depth` | `8.0` | 표시 최대 depth |
| `near_overlay_guard_enabled` | `false` | 가까운 거리 skip guard |
| `sprite_anchor_mode` | `center` | sprite anchor |
| `ground_anchor_fallback_to_center` | `true` | ground anchor 실패 시 center fallback |
| `clamp_sprite_to_screen` | `true` | sprite 화면 내 clamp |
| `max_state_age_sec` | `1.0` | 너무 오래된 state 무시 |
| `tf_timeout_sec` | `0.05` | TF lookup timeout |
| `sprite_path` | `assets/monster.png` | fallback 몬스터 이미지 |
| `sprite_sequence_enabled` | `true` | idle PNG frame sequence 사용 |
| `sprite_sequence_dir` | `assets/monster_idle` | idle animation frame 폴더 |
| `sprite_sequence_pattern` | `monster_*.png` | frame 파일 glob pattern |
| `sprite_sequence_fps` | `6.0` | animation FPS |
| `sprite_alpha` | `0.95` | monster sprite 투명도 |
| `escape_sprite_path` | `assets/escape_portal.png` | 탈출 위치 sprite |
| `escape_sprite_alpha` | `0.95` | 탈출 위치 sprite 투명도 |
| `sprite_min_px` | `20` | 최소 표시 크기 |
| `sprite_max_px` | `180` | 최대 표시 크기 |
| `sprite_width_scale` | `1.00` | 가로 배율 |
| `sprite_height_scale` | `0.85` | 세로 배율 |
| `publish_passthrough_when_empty` | `true` | 오브젝트가 없어도 원본 이미지 출력 |
| `debug_draw_bbox` | `false` | bbox 디버그 표시 |
| `debug_skip_reasons` | `true` | skip 이유 로그 |
| `debug_overlay_summary` | `false` | overlay summary 로그 |
| `occlusion_enabled` | `true` | map line-of-sight 기반 가림 |
| `map_yaml` | `''` | fallback map 경로. 실제 실행은 launch `map_yaml` 권장 |
| `unknown_is_blocked` | `true` | unknown cell을 막힌 공간으로 처리 |
| `occlusion_check_step` | `0.04` | occlusion 검사 간격 |

Overlay 쪽 map reader는 PGM `P5`/`P2`를 읽을 수 있습니다. 하지만 몬스터 스폰 노드가 `P5`를 요구하므로 전체 패키지 기준으로는 binary PGM `P5`를 사용하는 것이 맞습니다.
