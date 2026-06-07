#!/usr/bin/env bash
# clean_ros.sh — ROS 2 및 Gazebo 프로세스 정리 스크립트

echo "=== ROS 2 & Gazebo 프로세스 정리 시작 ==="

# 1. Gazebo 프로세스 강제 종료
echo "1. Gazebo 프로세스 종료 중..."
killall -9 gzserver gzclient 2>/dev/null || true
pkill -9 -f gazebo 2>/dev/null || true

# 2. ROS 2 런치 및 노드 프로세스 강제 종료
echo "2. ROS 2 노드 및 관련 프로세스 종료 중..."
pkill -9 -f ros2 2>/dev/null || true

# 개별 ROS 2 / Nav2 노드 및 서버 프로세스 정리 (editor/extension 프로세스 중단 방지)
for proc in game_manager monster_manager collision_monitor viz_node benchmark_recorder initialpose_publisher \
            planner_server controller_server bt_navigator behavior_server map_server amcl lifecycle_manager \
            waypoint_follower robot_state_publisher rviz2 laser_filters scan_to_scan_filter_chain nav2_container \
            component_container component_container_isolated static_transform_publisher; do
    pkill -9 -f "$proc" 2>/dev/null || true
done

# 3. ROS 2 데몬(daemon) 중지 (네트워크 상태 초기화)
echo "3. ROS 2 데몬 중지 중..."
ros2 daemon stop 2>/dev/null || true

echo "=== 정리 완료! 이제 새로운 터미널에서 깨끗하게 빌드/실행할 수 있습니다. ==="
