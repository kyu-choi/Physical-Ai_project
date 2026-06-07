# Documentation Index

`turtlebot_manual_hunt` 문서 모음입니다. 현재 문서는 실제 코드/설정 기준으로 정리되어 있습니다.

## 문서 목록

- [COMMANDS.md](COMMANDS.md): 실제 실행용 복붙 명령어
- [ARCHITECTURE.md](ARCHITECTURE.md): 노드 연결 구조와 데이터 흐름
- [CONFIGURATION_REFERENCE.md](CONFIGURATION_REFERENCE.md): launch 인자와 YAML 설정값
- [NODE_REFERENCE.md](NODE_REFERENCE.md): 노드별 역할, 토픽, 서비스
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md): 증상별 확인 순서

## 현재 기본 실행 철학

```text
기본 실행:
  RViz2를 켜지 않음(start_rviz:=false)
  rqt_image_view로 /image_monster 확인

디버깅 실행:
  start_rviz:=true
  RViz2에서 map, marker, TF, robot pose 확인
```

RViz2는 플레이 화면용이 아니라 디버깅용입니다. 실제 카메라 화면, 몬스터, 탈출 위치, HUD, 클리어 화면은 `/image_monster`에 합성되어 나갑니다.
