# T18 — game_time_limit 제거 구현 로그

## 수용 기준 검증

### 기준 1: 95초 경과 후 status==failed 미발생
```
ros2 launch mansions_of_ros game.launch.py open_rviz:=false
ros2 service call /game/start std_srvs/srv/Trigger {}
# 95초 대기
grep "TIME_LIMIT" /tmp/t18_verify.log  # 결과 없음
# 마지막 로그: [game_manager] 상태 → navigating
```
결과: **PASS** — `TIME_LIMIT` 로그 없음, 95초 후 `navigating` 유지

### 기준 2: /game/start → success=True
```
response: std_srvs.srv.Trigger_Response(success=True, message='게임 시작')
```
결과: **PASS**

### 기준 3: GameState.time_limit = 0.0
`game_manager.py` `_publish_state()`에서 `msg.time_limit = 0.0` 고정.
(구: `msg.time_limit = self._time_limit`)

## 변경 파일 목록

| 파일 | 변경 |
|---|---|
| `game_manager.py` | `_time_limit` 필드 제거, `elapsed >= _time_limit` 체크 제거, `time_limit=0.0` 고정 |
| `benchmark_recorder.py` | `_game_time_limit` 필드·CSV 헤더 컬럼 제거 |
| `config/mansions_params.yaml` | `game_time_limit: 90.0` 제거, `amcl_convergence_check: false` 복원 |
| `docs/interface-contract.md` | §3 `failed` 전이 설명 수정, §5 `game_time_limit` 제거 |
| `docs/benchmark-metrics.md` | runs.csv 헤더·표에서 `game_time_limit` 제거 |
| `benchmark_results/runs.csv` | 헤더·기존 행에서 `game_time_limit` 컬럼 제거 |
