# T10 구현 로그 — TF 실패 처리 + total_monsters 단일화

## 수용 기준 통과 방법

### 1. total_monsters 단일 출처 확인

변경 전: `mansions_params.yaml`에 3개 정의 중복
- `mansions_game.monsters_to_capture: 2`
- `monster_manager.total_monsters: 2`
- `game_manager.total_monsters: 2`

변경 후: `monster_manager.total_monsters` 하나만 존재.
`game_manager.py`는 `mm.get('total_monsters', 2)` (`mm = cfg['monster_manager']`)로 읽음.
`benchmark_recorder.py`는 이미 동일 경로로 읽고 있었음 (변경 없음).

### 2. TF 일시 끊김 — 노드 무중단 확인

각 노드 TF 처리 현황:

| 노드 | 처리 방식 |
|---|---|
| `benchmark_recorder` | `except Exception` → warn(throttle 1s) + return None → path 적산 스킵 (기존 완비) |
| `collision_monitor` | `except Exception` → warn(throttle 1s) + return None → `_check_distances` 스킵 (경고 **신규 추가**) |
| `game_manager` | `except Exception` → warn(throttle 1s) + return None → 첫 요소 폴백 선택 (경고 **신규 추가**) |
| `monster_manager` | `except Exception` → return (scan 발행 스킵, 기존 완비) |

스모크 테스트 결과:
```
결과: PASS=15, FAIL=0
모든 테스트 통과
```

## 변경 파일 목록

| 파일 | 변경 내용 |
|---|---|
| `config/mansions_params.yaml` | `game_manager.total_monsters` 제거, `mansions_game.monsters_to_capture` 제거 |
| `mansions_of_ros/game_manager.py` | `mm = cfg['monster_manager']` 추가, `total_monsters` 소스 변경, `_tf_warn_clock` + throttled warn 추가 |
| `mansions_of_ros/collision_monitor.py` | `_tf_warn_clock` + throttled warn 추가 |
| `docs/interface-contract.md` | §5 파라미터 표 갱신 — `total_monsters` SSOT 명시 |
| `PLAN.md` | T10 `[x]` 완료 처리 |
