# T14·T15·T17·T19 구현 로그 — 스폰 품질 개선 (Phase 3)

## 수용 기준 검증

### T14: 스폰 거리 제약 강화

**명령:**
```
bash .claude/skills/run-mansions-of-ros/smoke.sh
grep -E "(별|몬스터)" /tmp/mansions_launch.log
```

**관측 (seed=42):**
- 별 0 스폰: (2.50, 1.62)
- 몬스터 0 스폰: (3.62, 0.92) — 별까지 거리 ≈ 1.32m ✓ (< 3.0m)
- 몬스터 1 스폰: (3.57, 0.12) — 별까지 거리 ≈ 1.84m ✓ (< 3.0m)

**리셋 후 재스폰:**
- 별 0 스폰: (0.68, -0.02)
- 몬스터 0 스폰: (-1.58, -0.63) — 별까지 거리 ≈ 2.34m ✓
- 몬스터 1 스폰: (0.67, -2.63) — 별까지 거리 ≈ 2.61m ✓

**변경 사항:**
- `star_max_dist_from_spawn`: 3.0 → 1.5m
- `monster_max_dist_from_star`: 3.0m 신규 추가
- 스폰 순서 변경: 몬스터→별 → **별→몬스터** (별 위치 확정 후 거리 제약 적용)

---

### T15: 로봇 스폰 BFS 기반 전환 + 유효성 검증

**명령 (기본값 실행):**
```
ros2 launch mansions_of_ros game.launch.py open_rviz:=false
```

**관측:**
```
[monster_manager] BFS 스폰 자동 계산: (2.065, 0.515)
```
맵 기하 중앙 픽셀 (86, 86) → BFS → (2.065, 0.515) ✓

**명령 (범위 밖 좌표):**
```
ros2 launch mansions_of_ros game.launch.py spawn_x:=-3.5 spawn_y:=-3.5
```

**관측:**
```
RuntimeError: robot_spawn (-3.50, -3.50) 이 맵 범위 밖. 범위: x=[-2.26,6.34] y=[-3.81,4.84]
[ERROR] monster_manager-1: process has died
```
→ 노드 기동 실패 ✓

**변경 사항:**
- `robot_spawn_x/y` 기본값 -3.5 제거, sentinel=9999.0 적용
- `_OccupancyMap.bfs_center_free()` 추가
- `actual_spawn_x/y` ROS 파라미터 노출
- 스폰 실패 시 `_spawn_valid=False` → `/game/start` 거부
- `full_system.launch.py` launch-time BFS 계산으로 Gazebo 스폰 좌표 연동

---

### T17: AMCL 초기위치 자동 발행

**변경 사항:**
- `initialpose_publisher.py` 노드 신설 (3초 지연, 5회 발행)
- `full_system.launch.py` `TimerAction(period=3.0)` 으로 연동
- `setup.py` entry_points 추가

---

### T19: reset 시 Gazebo 로봇 위치 복원

**변경 사항:**
- `game_manager.py` `robot_spawn_x/y` 파라미터 추가
- `_reset_game()`에서 `/gazebo/set_entity_state` 비동기 호출 (서비스 없으면 경고만)
- `_reset_game()`에서 `/initialpose` 1회 발행해 AMCL 리셋

**Gazebo 없이 reset 시:**
```
[WARN] Gazebo set_entity_state 서비스 없음 — 텔레포트 건너뜀
```
→ `success=True` 반환 ✓ (smoke test에서 확인)

---

## 스모크 테스트 결과

```
결과: PASS=15, FAIL=0
모든 테스트 통과
```
