# T4: virtual_scan → global_costmap 주입 구현

**작업 ID:** PLAN T4 (P0-3 / G2, MON-04)  
**완료일:** 2026-06-05  
**대상 파일:** `src/mansions_of_ros/shared_resources/turtlebot3_navigation2/burger.yaml`

---

## 요약

Nav2 global_costmap의 obstacle_layer에 `/game/virtual_scan`을 observation_source로 추가했다.  
이로써 **전역 경로 계획기(NavfnPlanner)**가 몬스터 위치를 인식하고 우회 경로를 생성한다.

기존에는 local_costmap에만 virtual_scan이 주입되어 있었기 때문에, local planner(DWB)는 장애물을 피했지만  
global planner는 몬스터를 무시하고 관통 경로를 생성했다. 이번 수정으로 global path도 몬스터를 우회한다.

---

## 발견된 버그 함께 수정

`local_costmap.obstacle_layer.virtual_scan.topic`이 `/virtual_scan`으로 잘못 설정되어 있었다.  
실제 monster_manager 발행 토픽은 `/game/virtual_scan`이므로, local costmap이 virtual_scan을 **수신하지 못하고 있던 상태**였다.

| 위치 | 변경 전 | 변경 후 |
|------|---------|---------|
| `local_costmap.obstacle_layer.virtual_scan.topic` | `/virtual_scan` | `/game/virtual_scan` |
| `global_costmap.obstacle_layer.observation_sources` | `scan` | `scan virtual_scan` |
| `global_costmap.obstacle_layer.virtual_scan` | (없음) | 추가됨 |

---

## 변경 내용 (burger.yaml)

### 1. local_costmap 토픽명 수정 (버그 픽스)

```yaml
# 수정 전
local_costmap:
  obstacle_layer:
    virtual_scan:
      topic: /virtual_scan   # 잘못된 토픽명

# 수정 후
local_costmap:
  obstacle_layer:
    virtual_scan:
      topic: /game/virtual_scan   # 인터페이스 계약에 맞는 올바른 토픽명
```

### 2. global_costmap obstacle_layer에 virtual_scan 추가

```yaml
# 수정 전
global_costmap:
  obstacle_layer:
    observation_sources: scan
    scan:
      topic: /scan
      ...

# 수정 후
global_costmap:
  obstacle_layer:
    observation_sources: scan virtual_scan
    scan:
      topic: /scan
      ...
    virtual_scan:
      topic: /game/virtual_scan
      max_obstacle_height: 2.0
      clearing: True
      marking: True
      data_type: "LaserScan"
      raytrace_max_range: 5.0
      raytrace_min_range: 0.0
      obstacle_max_range: 4.5
      obstacle_min_range: 0.0
```

---

## 설계 결정

### virtual_scan을 voxel_layer에는 추가하지 않은 이유

global_costmap의 voxel_layer는 3D 점유 격자를 유지하며 주로 실제 LiDAR 센서 데이터 처리를 위한 것이다.  
virtual_scan은 게임 논리로 생성된 2D LaserScan이므로 obstacle_layer(2D)에만 주입하는 것이 적절하다.  
local_costmap의 기존 구현도 동일한 패턴(virtual_scan은 obstacle_layer에만)을 따르고 있다.

### raytrace_max_range / obstacle_max_range 값

local_costmap의 virtual_scan 설정과 동일하게 적용:
- `raytrace_max_range: 5.0` — 광선 추적 최대 거리 (실제 LiDAR 3.0m보다 길게, 몬스터 감지 거리 확보)
- `obstacle_max_range: 4.5` — 장애물 마킹 최대 거리

global_costmap은 맵 전체를 커버하므로 값을 줄일 이유가 없다.

---

## 수용 기준 달성 방법

**검증 절차:**
1. 전체 시스템 실행 (Gazebo + Nav2 + 게임 노드)
2. `/game/start` 호출 후 RViz2 확인
3. global_costmap에 몬스터 위치가 장애물로 표시되는지 확인
4. NavfnPlanner가 생성하는 global path가 몬스터를 우회하는지 확인

**기대 관측:**
- RViz2 `Global Costmap` 레이어에 몬스터 주변으로 inflation된 장애물 영역이 보임
- global path가 몬스터를 관통하지 않고 우회하는 경로 생성

---

## 관련 파일

- `src/mansions_of_ros/shared_resources/turtlebot3_navigation2/burger.yaml` — Nav2 파라미터 (수정됨)
- `src/mansions_of_ros/mansions_of_ros/monster_manager.py:218` — `/game/virtual_scan` 발행
- `docs/interface-contract.md` — 인터페이스 계약 (T4 완료 상태로 갱신)
- `PLAN.md` — T4 체크박스 완료 처리

---

## 인터페이스 계약 업데이트 (docs/interface-contract.md)

```markdown
# 변경 전
| `/game/virtual_scan` | ... | **costmap 주입.** 현재 local만, global 추가 예정(PLAN T4) |

# 변경 후
| `/game/virtual_scan` | ... | **costmap 주입.** local + global 양쪽 obstacle_layer에 주입(PLAN T4 완료) |
```
