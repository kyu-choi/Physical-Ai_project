import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition, UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    hunt_pkg_dir = get_package_share_directory('turtlebot_manual_hunt')
    nav2_pkg_dir = get_package_share_directory('nav2_bringup')

    nav2_launch_dir = os.path.join(nav2_pkg_dir, 'launch')

    default_virtual_monster_config = os.path.join(
        hunt_pkg_dir,
        'config',
        'real_virtual_obstacles.yaml',
    )
    default_image_overlay_config = os.path.join(
        hunt_pkg_dir,
        'config',
        'real_monster_image_overlay.yaml',
    )
    default_rviz_config = os.path.join(
        hunt_pkg_dir,
        'rviz',
        'manual_hunt.rviz',
    )
    default_manual_hunt_config = os.path.join(
        hunt_pkg_dir,
        'config',
        'manual_hunt.yaml',
    )

    return LaunchDescription([
        DeclareLaunchArgument(
            'map_yaml',
            default_value='',
            description='Required. Absolute path to the map yaml used by AMCL and monster map filtering.',
        ),
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        DeclareLaunchArgument('autostart', default_value='true'),

        # AMCL initial pose. This removes the need to click 2D Pose Estimate in RViz.
        # Pass map-specific values with initial_pose_x/y/yaw when the map origin differs.
        DeclareLaunchArgument('auto_initial_pose', default_value='true'),
        DeclareLaunchArgument('initial_pose_topic', default_value='/initialpose'),
        DeclareLaunchArgument('initial_pose_frame', default_value='map'),
        DeclareLaunchArgument('initial_pose_robot_frame', default_value='base_scan'),
        DeclareLaunchArgument('initial_pose_x', default_value='0.0'),
        DeclareLaunchArgument('initial_pose_y', default_value='0.0'),
        DeclareLaunchArgument('initial_pose_yaw', default_value='0.0'),
        DeclareLaunchArgument('initial_pose_publish_delay_sec', default_value='1.0'),
        DeclareLaunchArgument('initial_pose_publish_period_sec', default_value='0.5'),
        DeclareLaunchArgument('initial_pose_repeat_count', default_value='20'),
        DeclareLaunchArgument('initial_pose_stop_when_tf_available', default_value='false'),
        DeclareLaunchArgument('initial_pose_wait_for_subscriber', default_value='true'),
        DeclareLaunchArgument('initial_pose_min_subscriber_count', default_value='1'),
        DeclareLaunchArgument('initial_pose_subscriber_wait_timeout_sec', default_value='30.0'),
        DeclareLaunchArgument('initial_pose_republish_on_parameter_update', default_value='true'),
        DeclareLaunchArgument('initial_pose_parameter_update_delay_sec', default_value='0.5'),
        DeclareLaunchArgument('initial_pose_republish_service_name', default_value='/manual_hunt/republish_initial_pose'),
        DeclareLaunchArgument(
            'manual_hunt_config_file',
            default_value=default_manual_hunt_config,
            description='Reserved config for future manual hunt state/teleop nodes.',
        ),
        DeclareLaunchArgument('target_kill_count', default_value='3'),
        DeclareLaunchArgument('spawned_monster_count', default_value='3'),
        DeclareLaunchArgument('public_attack_service_name', default_value='/manual_hunt/attack'),
        DeclareLaunchArgument('clear_service_name', default_value='/clear_nearest_virtual_obstacle'),
        DeclareLaunchArgument('hunt_status_topic', default_value='/manual_hunt/status'),
        DeclareLaunchArgument('hunt_progress_topic', default_value='/manual_hunt/progress'),
        DeclareLaunchArgument('kill_count_topic', default_value='/manual_hunt/kill_count'),
        DeclareLaunchArgument('remaining_topic', default_value='/manual_hunt/remaining'),
        DeclareLaunchArgument('escape_enabled', default_value='true'),
        DeclareLaunchArgument('spawn_escape_service_name', default_value='/spawn_escape_virtual_obstacle'),
        DeclareLaunchArgument('reset_escape_service_name', default_value='/reset_escape_virtual_obstacle'),
        DeclareLaunchArgument('check_escape_service_name', default_value='/check_escape_reached'),

        # Camera/image wiring. Use compressed mode when the real robot laptop only
        # exposes a compressed image stream.
        DeclareLaunchArgument('image_topic', default_value='/image_raw'),
        DeclareLaunchArgument('compressed_image_topic', default_value='/image_repub/compressed'),
        DeclareLaunchArgument('raw_image_topic', default_value='/image_repub/raw'),
        DeclareLaunchArgument('use_compressed_image', default_value='true'),
        DeclareLaunchArgument('camera_info_topic', default_value='/camera_info'),
        DeclareLaunchArgument('camera_frame', default_value='camera'),
        DeclareLaunchArgument('scan_frame', default_value='base_scan'),
        DeclareLaunchArgument('monster_state_topic', default_value='/virtual_monster_states'),
        DeclareLaunchArgument('base_overlay_topic', default_value='/image_monster_base'),
        DeclareLaunchArgument('final_image_topic', default_value='/image_monster'),
        DeclareLaunchArgument('show_hud', default_value='true'),
        DeclareLaunchArgument('enable_keyboard_shutdown_game', default_value='true'),
        DeclareLaunchArgument('shutdown_game_service_name', default_value='/manual_hunt/shutdown_game'),
        DeclareLaunchArgument('shutdown_game_delay_sec', default_value='0.25'),

        # Temporary camera TF defaults from the existing real TurtleBot overlay test.
        DeclareLaunchArgument('publish_static_camera_tf', default_value='true'),
        DeclareLaunchArgument('camera_tf_parent_frame', default_value='base_scan'),
        DeclareLaunchArgument('camera_tf_child_frame', default_value='camera'),
        DeclareLaunchArgument('camera_tf_x', default_value='0.08'),
        DeclareLaunchArgument('camera_tf_y', default_value='0.00'),
        DeclareLaunchArgument('camera_tf_z', default_value='0.10'),
        DeclareLaunchArgument('camera_tf_roll', default_value='0.0'),
        DeclareLaunchArgument('camera_tf_pitch', default_value='0.0'),
        DeclareLaunchArgument('camera_tf_yaw', default_value='0.0'),

        DeclareLaunchArgument(
            'virtual_monster_config_file',
            default_value=default_virtual_monster_config,
        ),
        DeclareLaunchArgument(
            'image_overlay_config_file',
            default_value=default_image_overlay_config,
        ),
        DeclareLaunchArgument('debug_skip_reasons', default_value='true'),
        DeclareLaunchArgument('debug_overlay_summary', default_value='false'),
        DeclareLaunchArgument('occlusion_enabled', default_value='true'),
        DeclareLaunchArgument('unknown_is_blocked', default_value='true'),
        DeclareLaunchArgument('ground_anchor_fallback_to_center', default_value='true'),
        DeclareLaunchArgument('clamp_sprite_to_screen', default_value='true'),

        DeclareLaunchArgument('start_rviz', default_value='false'),
        DeclareLaunchArgument('rviz_config', default_value=default_rviz_config),

        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(nav2_launch_dir, 'localization_launch.py')
            ),
            launch_arguments={
                'map': LaunchConfiguration('map_yaml'),
                'use_sim_time': LaunchConfiguration('use_sim_time'),
                'autostart': LaunchConfiguration('autostart'),
            }.items(),
        ),

        Node(
            package='turtlebot_manual_hunt',
            executable='auto_initial_pose',
            name='manual_hunt_auto_initial_pose',
            output='screen',
            condition=IfCondition(LaunchConfiguration('auto_initial_pose')),
            parameters=[{
                'enabled': True,
                'initial_pose_topic': LaunchConfiguration('initial_pose_topic'),
                'frame_id': LaunchConfiguration('initial_pose_frame'),
                'robot_frame': LaunchConfiguration('initial_pose_robot_frame'),
                'x': ParameterValue(LaunchConfiguration('initial_pose_x'), value_type=float),
                'y': ParameterValue(LaunchConfiguration('initial_pose_y'), value_type=float),
                'yaw': ParameterValue(LaunchConfiguration('initial_pose_yaw'), value_type=float),
                'publish_delay_sec': ParameterValue(
                    LaunchConfiguration('initial_pose_publish_delay_sec'),
                    value_type=float,
                ),
                'publish_period_sec': ParameterValue(
                    LaunchConfiguration('initial_pose_publish_period_sec'),
                    value_type=float,
                ),
                'repeat_count': ParameterValue(
                    LaunchConfiguration('initial_pose_repeat_count'),
                    value_type=int,
                ),
                'stop_when_tf_available': ParameterValue(
                    LaunchConfiguration('initial_pose_stop_when_tf_available'),
                    value_type=bool,
                ),
                'wait_for_subscriber': ParameterValue(
                    LaunchConfiguration('initial_pose_wait_for_subscriber'),
                    value_type=bool,
                ),
                'min_subscriber_count': ParameterValue(
                    LaunchConfiguration('initial_pose_min_subscriber_count'),
                    value_type=int,
                ),
                'subscriber_wait_timeout_sec': ParameterValue(
                    LaunchConfiguration('initial_pose_subscriber_wait_timeout_sec'),
                    value_type=float,
                ),
                'republish_on_parameter_update': ParameterValue(
                    LaunchConfiguration('initial_pose_republish_on_parameter_update'),
                    value_type=bool,
                ),
                'parameter_update_delay_sec': ParameterValue(
                    LaunchConfiguration('initial_pose_parameter_update_delay_sec'),
                    value_type=float,
                ),
                'republish_service_name': LaunchConfiguration('initial_pose_republish_service_name'),
                'use_sim_time': ParameterValue(
                    LaunchConfiguration('use_sim_time'),
                    value_type=bool,
                ),
            }],
        ),

        Node(
            package='tf2_ros',
            executable='static_transform_publisher',
            name='manual_hunt_camera_static_tf_publisher',
            output='screen',
            condition=IfCondition(LaunchConfiguration('publish_static_camera_tf')),
            arguments=[
                '--x', LaunchConfiguration('camera_tf_x'),
                '--y', LaunchConfiguration('camera_tf_y'),
                '--z', LaunchConfiguration('camera_tf_z'),
                '--roll', LaunchConfiguration('camera_tf_roll'),
                '--pitch', LaunchConfiguration('camera_tf_pitch'),
                '--yaw', LaunchConfiguration('camera_tf_yaw'),
                '--frame-id', LaunchConfiguration('camera_tf_parent_frame'),
                '--child-frame-id', LaunchConfiguration('camera_tf_child_frame'),
            ],
        ),

        Node(
            package='image_transport',
            executable='republish',
            name='manual_hunt_image_republish_compressed_to_raw',
            output='screen',
            condition=IfCondition(LaunchConfiguration('use_compressed_image')),
            arguments=['compressed', 'raw'],
            remappings=[
                ('in/compressed', LaunchConfiguration('compressed_image_topic')),
                ('out', LaunchConfiguration('raw_image_topic')),
            ],
        ),

        Node(
            package='turtlebot_manual_hunt',
            executable='virtual_dynamic_obstacles',
            name='manual_hunt_virtual_dynamic_obstacles',
            output='screen',
            parameters=[{
                'config_file': LaunchConfiguration('virtual_monster_config_file'),
                'obstacle_frame': 'map',
                'scan_frame': LaunchConfiguration('scan_frame'),
                'scan_topic': '/virtual_scan',
                'marker_topic': '/virtual_obstacle_markers',
                'state_topic': LaunchConfiguration('monster_state_topic'),
                'clear_service_name': LaunchConfiguration('clear_service_name'),
                'reset_service_name': '/reset_virtual_obstacles',
                'spawn_escape_service_name': LaunchConfiguration('spawn_escape_service_name'),
                'reset_escape_service_name': LaunchConfiguration('reset_escape_service_name'),
                'check_escape_service_name': LaunchConfiguration('check_escape_service_name'),
                'map_yaml': LaunchConfiguration('map_yaml'),
                'target_count': ParameterValue(
                    LaunchConfiguration('spawned_monster_count'),
                    value_type=int,
                ),
                'use_sim_time': ParameterValue(
                    LaunchConfiguration('use_sim_time'),
                    value_type=bool,
                ),
            }],
        ),

        Node(
            package='turtlebot_manual_hunt',
            executable='monster_image_overlay',
            name='manual_hunt_monster_image_overlay',
            output='screen',
            condition=UnlessCondition(LaunchConfiguration('use_compressed_image')),
            parameters=[{
                'config_file': LaunchConfiguration('image_overlay_config_file'),
                'image_topic': LaunchConfiguration('image_topic'),
                'camera_info_topic': LaunchConfiguration('camera_info_topic'),
                'state_topic': LaunchConfiguration('monster_state_topic'),
                'output_topic': LaunchConfiguration('base_overlay_topic'),
                'camera_frame': LaunchConfiguration('camera_frame'),
                'map_yaml': LaunchConfiguration('map_yaml'),
                'debug_skip_reasons': ParameterValue(
                    LaunchConfiguration('debug_skip_reasons'),
                    value_type=bool,
                ),
                'debug_overlay_summary': ParameterValue(
                    LaunchConfiguration('debug_overlay_summary'),
                    value_type=bool,
                ),
                'occlusion_enabled': ParameterValue(
                    LaunchConfiguration('occlusion_enabled'),
                    value_type=bool,
                ),
                'unknown_is_blocked': ParameterValue(
                    LaunchConfiguration('unknown_is_blocked'),
                    value_type=bool,
                ),
                'ground_anchor_fallback_to_center': ParameterValue(
                    LaunchConfiguration('ground_anchor_fallback_to_center'),
                    value_type=bool,
                ),
                'clamp_sprite_to_screen': ParameterValue(
                    LaunchConfiguration('clamp_sprite_to_screen'),
                    value_type=bool,
                ),
                'use_sim_time': ParameterValue(
                    LaunchConfiguration('use_sim_time'),
                    value_type=bool,
                ),
            }],
        ),

        Node(
            package='turtlebot_manual_hunt',
            executable='monster_image_overlay',
            name='manual_hunt_monster_image_overlay',
            output='screen',
            condition=IfCondition(LaunchConfiguration('use_compressed_image')),
            parameters=[{
                'config_file': LaunchConfiguration('image_overlay_config_file'),
                'image_topic': LaunchConfiguration('raw_image_topic'),
                'camera_info_topic': LaunchConfiguration('camera_info_topic'),
                'state_topic': LaunchConfiguration('monster_state_topic'),
                'output_topic': LaunchConfiguration('base_overlay_topic'),
                'camera_frame': LaunchConfiguration('camera_frame'),
                'map_yaml': LaunchConfiguration('map_yaml'),
                'debug_skip_reasons': ParameterValue(
                    LaunchConfiguration('debug_skip_reasons'),
                    value_type=bool,
                ),
                'debug_overlay_summary': ParameterValue(
                    LaunchConfiguration('debug_overlay_summary'),
                    value_type=bool,
                ),
                'occlusion_enabled': ParameterValue(
                    LaunchConfiguration('occlusion_enabled'),
                    value_type=bool,
                ),
                'unknown_is_blocked': ParameterValue(
                    LaunchConfiguration('unknown_is_blocked'),
                    value_type=bool,
                ),
                'ground_anchor_fallback_to_center': ParameterValue(
                    LaunchConfiguration('ground_anchor_fallback_to_center'),
                    value_type=bool,
                ),
                'clamp_sprite_to_screen': ParameterValue(
                    LaunchConfiguration('clamp_sprite_to_screen'),
                    value_type=bool,
                ),
                'use_sim_time': ParameterValue(
                    LaunchConfiguration('use_sim_time'),
                    value_type=bool,
                ),
            }],
        ),

        Node(
            package='turtlebot_manual_hunt',
            executable='manual_hunt_state',
            name='manual_hunt_state',
            output='screen',
            parameters=[
                LaunchConfiguration('manual_hunt_config_file'),
                {
                    'target_kill_count': ParameterValue(
                        LaunchConfiguration('target_kill_count'),
                        value_type=int,
                    ),
                    'public_attack_service_name': LaunchConfiguration(
                        'public_attack_service_name'
                    ),
                    'clear_service_name': LaunchConfiguration('clear_service_name'),
                    'spawn_escape_service_name': LaunchConfiguration('spawn_escape_service_name'),
                    'check_escape_service_name': LaunchConfiguration('check_escape_service_name'),
                    'status_topic': LaunchConfiguration('hunt_status_topic'),
                    'progress_topic': LaunchConfiguration('hunt_progress_topic'),
                    'kill_count_topic': LaunchConfiguration('kill_count_topic'),
                    'remaining_topic': LaunchConfiguration('remaining_topic'),
                    'escape_enabled': ParameterValue(
                        LaunchConfiguration('escape_enabled'),
                        value_type=bool,
                    ),
                    'use_sim_time': ParameterValue(
                        LaunchConfiguration('use_sim_time'),
                        value_type=bool,
                    ),
                },
            ],
        ),

        Node(
            package='turtlebot_manual_hunt',
            executable='image_hud',
            name='manual_hunt_image_hud',
            output='screen',
            condition=IfCondition(LaunchConfiguration('show_hud')),
            parameters=[
                LaunchConfiguration('manual_hunt_config_file'),
                {
                    'image_topic': LaunchConfiguration('base_overlay_topic'),
                    'output_topic': LaunchConfiguration('final_image_topic'),
                    'progress_topic': LaunchConfiguration('hunt_progress_topic'),
                    'target_kill_count': ParameterValue(
                        LaunchConfiguration('target_kill_count'),
                        value_type=int,
                    ),
                    'use_sim_time': ParameterValue(
                        LaunchConfiguration('use_sim_time'),
                        value_type=bool,
                    ),
                },
            ],
        ),


        Node(
            package='turtlebot_manual_hunt',
            executable='shutdown_game',
            name='manual_hunt_shutdown_game',
            output='screen',
            condition=IfCondition(LaunchConfiguration('enable_keyboard_shutdown_game')),
            parameters=[{
                'service_name': LaunchConfiguration('shutdown_game_service_name'),
                'enabled': True,
                'shutdown_delay_sec': ParameterValue(
                    LaunchConfiguration('shutdown_game_delay_sec'),
                    value_type=float,
                ),
            }],
        ),

        Node(
            package='rviz2',
            executable='rviz2',
            name='manual_hunt_rviz',
            output='screen',
            condition=IfCondition(LaunchConfiguration('start_rviz')),
            arguments=['-d', LaunchConfiguration('rviz_config')],
            parameters=[{'use_sim_time': LaunchConfiguration('use_sim_time')}],
        ),
    ])
