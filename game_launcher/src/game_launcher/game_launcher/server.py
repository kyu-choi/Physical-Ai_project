import asyncio
import json
import math
import os
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional

import cv2
import rclpy
import tf2_ros
import uvicorn
import yaml
from ament_index_python.packages import get_package_share_directory
from cv_bridge import CvBridge
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from geometry_msgs.msg import Twist
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from rclpy.time import Time
from sensor_msgs.msg import Image
from std_msgs.msg import String
from std_srvs.srv import Trigger

from game_launcher.mode_manager import ModeManager

try:
    from nav_msgs.msg import OccupancyGrid
except ImportError:
    OccupancyGrid = None


class WebRosBridge(Node):
    def __init__(self) -> None:
        super().__init__('game_launcher_web_bridge')
        self.bridge = CvBridge()
        self.lock = threading.Lock()
        self.manual_progress = {'status': 'disconnected'}
        self.auto_state = {'status': 'disconnected'}
        self.auto_completion_id = 0
        self.auto_completion_elapsed_time: Optional[float] = None
        self.auto_restart_status = ''
        self.auto_restart_message = ''
        self._mission_complete_handled = False
        self.auto_map = {'available': False}
        self.auto_scene = {
            'robot': None,
            'monsters': [],
            'stars': [],
            'exit': None,
        }
        self.latest_jpeg: Optional[bytes] = None
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)

        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.attack_client = self.create_client(Trigger, '/manual_hunt/attack')
        self.manual_reset_client = self.create_client(Trigger, '/manual_hunt/reset_mission')
        self.game_start_client = self.create_client(Trigger, '/game/start')
        self.game_reset_client = self.create_client(Trigger, '/game/reset')

        self.create_subscription(String, '/manual_hunt/progress', self._on_manual_progress, 10)
        self.create_subscription(Image, '/image_monster', self._on_image, 10)
        map_qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )
        if OccupancyGrid is not None:
            self.create_subscription(OccupancyGrid, '/map', self._on_map, map_qos)
        else:
            self.get_logger().warning(
                'nav_msgs Python module is unavailable. The auto map will use the map YAML fallback.'
            )
        self.create_timer(0.2, self._update_robot_pose)
        self._create_optional_auto_subscription()

    def _create_optional_auto_subscription(self) -> None:
        try:
            from game_msgs.msg import Exit, GameState, MonsterArray, StarArray
        except ImportError:
            self.get_logger().warning(
                'game_msgs is unavailable. Auto mode can start, but web state stays disconnected.'
            )
            return
        self.create_subscription(GameState, '/game/state', self._on_auto_state, 10)
        self.create_subscription(MonsterArray, '/game/monsters', self._on_monsters, 10)
        self.create_subscription(StarArray, '/game/stars', self._on_stars, 10)
        self.create_subscription(Exit, '/game/exit', self._on_exit, 10)

    def _on_map(self, msg) -> None:
        q = msg.info.origin.orientation
        yaw = self._yaw_from_quaternion(q.x, q.y, q.z, q.w)
        with self.lock:
            self.auto_map = {
                'available': True,
                'width': msg.info.width,
                'height': msg.info.height,
                'resolution': msg.info.resolution,
                'origin': {
                    'x': msg.info.origin.position.x,
                    'y': msg.info.origin.position.y,
                    'yaw': yaw,
                },
                'data': list(msg.data),
            }

    def load_map_yaml(self, map_yaml_path: Path) -> None:
        if not map_yaml_path.is_file():
            self.get_logger().warning(f'Auto map fallback does not exist: {map_yaml_path}')
            return
        try:
            config = yaml.safe_load(map_yaml_path.read_text())
            image_path = Path(config['image'])
            if not image_path.is_absolute():
                image_path = map_yaml_path.parent / image_path
            image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
            if image is None:
                raise ValueError(f'failed to read map image: {image_path}')
            negate = bool(config.get('negate', 0))
            occupied_threshold = float(config.get('occupied_thresh', 0.65))
            free_threshold = float(config.get('free_thresh', 0.25))
            data = []
            for pixel in image[::-1].reshape(-1):
                occupancy = float(pixel) / 255.0 if negate else (255.0 - float(pixel)) / 255.0
                if occupancy > occupied_threshold:
                    data.append(100)
                elif occupancy < free_threshold:
                    data.append(0)
                else:
                    data.append(-1)
            origin = config.get('origin', [0.0, 0.0, 0.0])
            with self.lock:
                self.auto_map = {
                    'available': True,
                    'width': int(image.shape[1]),
                    'height': int(image.shape[0]),
                    'resolution': float(config['resolution']),
                    'origin': {
                        'x': float(origin[0]),
                        'y': float(origin[1]),
                        'yaw': float(origin[2]),
                    },
                    'data': data,
                    'source': 'yaml_fallback',
                }
            self.get_logger().info(f'Loaded auto map fallback: {map_yaml_path}')
        except Exception as exc:
            self.get_logger().warning(f'Failed to load auto map fallback: {exc}')

    def _update_robot_pose(self) -> None:
        try:
            transform = self.tf_buffer.lookup_transform('map', 'base_footprint', Time())
        except Exception:
            return
        t = transform.transform.translation
        q = transform.transform.rotation
        robot = {
            'x': t.x,
            'y': t.y,
            'yaw': self._yaw_from_quaternion(q.x, q.y, q.z, q.w),
        }
        with self.lock:
            self.auto_scene['robot'] = robot

    def _on_monsters(self, msg) -> None:
        monsters = [
            {'id': item.id, 'x': item.position.x, 'y': item.position.y, 'state': item.state}
            for item in msg.monsters
        ]
        with self.lock:
            self.auto_scene['monsters'] = monsters

    def _on_stars(self, msg) -> None:
        stars = [
            {'id': item.id, 'x': item.position.x, 'y': item.position.y, 'collected': item.collected}
            for item in msg.stars
        ]
        with self.lock:
            self.auto_scene['stars'] = stars

    def _on_exit(self, msg) -> None:
        with self.lock:
            self.auto_scene['exit'] = {
                'x': msg.position.x,
                'y': msg.position.y,
                'active': msg.active,
            }

    def _on_manual_progress(self, msg: String) -> None:
        try:
            progress = json.loads(msg.data)
        except json.JSONDecodeError:
            progress = {'status': msg.data}
        with self.lock:
            self.manual_progress = progress

    def _on_auto_state(self, msg) -> None:
        should_restart = False
        with self.lock:
            if msg.status == 'mission_complete' and not self._mission_complete_handled:
                self._mission_complete_handled = True
                self.auto_completion_id += 1
                self.auto_completion_elapsed_time = round(msg.elapsed_time, 1)
                self.auto_restart_status = 'pending'
                self.auto_restart_message = 'Returning robot to the initial position'
                should_restart = True
            elif msg.status != 'mission_complete':
                self._mission_complete_handled = False

            self.auto_state = {
                'status': msg.status,
                'score': msg.score,
                'kills': msg.kills,
                'elapsed_time': round(msg.elapsed_time, 1),
                'time_limit': round(msg.time_limit, 1),
                'exit_active': msg.exit_active,
                'power_mode': msg.power_mode,
                'completion_id': self.auto_completion_id,
                'completion_elapsed_time': self.auto_completion_elapsed_time,
                'restart_status': self.auto_restart_status,
                'restart_message': self.auto_restart_message,
            }

        if should_restart:
            threading.Thread(
                target=self._restart_after_completion,
                args=(self.auto_completion_id,),
                daemon=True,
            ).start()

    def _restart_after_completion(self, completion_id: int) -> None:
        try:
            result = self.call_trigger(self.game_reset_client)
        except Exception as exc:
            result = {'ok': False, 'message': str(exc)}
        with self.lock:
            if completion_id != self.auto_completion_id:
                return
            self.auto_restart_status = 'succeeded' if result['ok'] else 'failed'
            self.auto_restart_message = result['message']
            self.auto_state.update({
                'completion_id': self.auto_completion_id,
                'completion_elapsed_time': self.auto_completion_elapsed_time,
                'restart_status': self.auto_restart_status,
                'restart_message': self.auto_restart_message,
            })

        if result['ok']:
            self.get_logger().info('Mission complete: automatic restart command succeeded')
        else:
            self.get_logger().error(
                f'Mission complete: automatic restart command failed ({result["message"]})'
            )

    def _on_image(self, msg: Image) -> None:
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
            ok, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                with self.lock:
                    self.latest_jpeg = encoded.tobytes()
        except Exception as exc:
            self.get_logger().warning(f'Failed to encode /image_monster: {exc}')

    def snapshot(self, name: str) -> dict:
        with self.lock:
            value = self.manual_progress if name == 'manual' else self.auto_state
            return dict(value)

    def map_snapshot(self) -> dict:
        with self.lock:
            return dict(self.auto_map)

    def scene_snapshot(self) -> dict:
        with self.lock:
            return {
                'robot': dict(self.auto_scene['robot']) if self.auto_scene['robot'] else None,
                'monsters': [dict(item) for item in self.auto_scene['monsters']],
                'stars': [dict(item) for item in self.auto_scene['stars']],
                'exit': dict(self.auto_scene['exit']) if self.auto_scene['exit'] else None,
            }

    @staticmethod
    def _yaw_from_quaternion(x: float, y: float, z: float, w: float) -> float:
        return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))

    def jpeg(self) -> Optional[bytes]:
        with self.lock:
            return self.latest_jpeg

    def publish_velocity(self, linear: float, angular: float) -> None:
        msg = Twist()
        msg.linear.x = max(-0.22, min(0.22, float(linear)))
        msg.angular.z = max(-1.5, min(1.5, float(angular)))
        self.cmd_pub.publish(msg)

    def call_trigger(self, client, timeout: float = 3.0) -> dict:
        if not client.wait_for_service(timeout_sec=0.5):
            return {'ok': False, 'message': 'ROS service is unavailable'}
        future = client.call_async(Trigger.Request())
        deadline = time.monotonic() + timeout
        while not future.done() and time.monotonic() < deadline:
            time.sleep(0.02)
        if not future.done():
            return {'ok': False, 'message': 'ROS service timed out'}
        response = future.result()
        return {'ok': bool(response.success), 'message': response.message}


def create_app(
    node: WebRosBridge,
    modes: ModeManager,
    web_dir: Path,
    shutdown_event: threading.Event,
) -> FastAPI:
    app = FastAPI(title='TurtleBot Game Launcher')

    @app.get('/')
    def index():
        return FileResponse(web_dir / 'index.html')

    @app.get('/manual')
    def manual_page():
        return FileResponse(web_dir / 'manual.html')

    @app.get('/auto')
    def auto_page():
        return FileResponse(web_dir / 'auto.html')

    @app.get('/assets/{filename}')
    def asset(filename: str):
        path = web_dir / filename
        if not path.is_file() or path.parent != web_dir:
            raise HTTPException(status_code=404)
        return FileResponse(path)

    @app.get('/api/mode/status')
    def mode_status():
        return modes.status()

    @app.post('/api/mode/start/{mode}')
    def start_mode(mode: str):
        result = modes.start(mode)
        if not result['ok']:
            raise HTTPException(status_code=409, detail=result['message'])
        return result

    @app.post('/api/mode/stop')
    def stop_mode():
        node.publish_velocity(0.0, 0.0)
        return modes.stop()

    @app.post('/api/system/shutdown')
    def shutdown_system():
        def worker():
            launch_parent_pid = os.getppid()
            try:
                time.sleep(0.6)
                node.publish_velocity(0.0, 0.0)
                modes.stop()
                clean_script = modes.auto_workspace / 'clean_ros.sh'
                if clean_script.is_file():
                    try:
                        subprocess.run(
                            ['bash', str(clean_script)],
                            cwd=str(modes.auto_workspace),
                            timeout=40,
                            check=False,
                        )
                    except subprocess.TimeoutExpired:
                        node.get_logger().warning('clean_ros.sh timed out')
            except Exception as exc:
                node.get_logger().error(f'System shutdown cleanup failed: {exc}')
            finally:
                try:
                    os.kill(launch_parent_pid, signal.SIGINT)
                except OSError:
                    pass
                shutdown_event.set()

        threading.Thread(target=worker, daemon=True).start()
        return {'ok': True}

    @app.get('/api/manual/progress')
    def manual_progress():
        return node.snapshot('manual')

    @app.post('/api/manual/cmd_vel')
    def manual_cmd_vel(payload: dict):
        node.publish_velocity(payload.get('linear', 0.0), payload.get('angular', 0.0))
        return {'ok': True}

    @app.post('/api/manual/attack')
    def manual_attack():
        return node.call_trigger(node.attack_client)

    @app.post('/api/manual/reset')
    def manual_reset():
        return node.call_trigger(node.manual_reset_client)

    @app.get('/api/manual/video')
    async def manual_video():
        async def stream():
            while True:
                jpeg = node.jpeg()
                if jpeg:
                    yield (
                        b'--frame\r\nContent-Type: image/jpeg\r\n\r\n'
                        + jpeg
                        + b'\r\n'
                    )
                await asyncio.sleep(0.08)

        return StreamingResponse(
            stream(),
            media_type='multipart/x-mixed-replace; boundary=frame',
        )

    @app.get('/api/auto/state')
    def auto_state():
        return node.snapshot('auto')

    @app.get('/api/auto/map')
    def auto_map():
        return node.map_snapshot()

    @app.get('/api/auto/scene')
    def auto_scene():
        return node.scene_snapshot()

    @app.post('/api/auto/start')
    def auto_start():
        if not modes.status()['auto_ready']:
            return {'ok': False, 'message': 'Robot position is still being initialized'}
        return node.call_trigger(node.game_start_client)

    @app.post('/api/auto/reset')
    def auto_reset():
        return node.call_trigger(node.game_reset_client)

    return app


def main(args=None) -> None:
    rclpy.init(args=args)
    node = WebRosBridge()
    node.declare_parameter('web_port', 8080)
    node.declare_parameter('manual_workspace', '')
    node.declare_parameter('auto_workspace', '')
    node.declare_parameter('manual_map', '')
    node.declare_parameter('auto_seed', 42)
    node.declare_parameter('auto_nav2_params', '')

    web_dir = Path(get_package_share_directory('game_launcher')) / 'web'
    modes = ModeManager(
        node.get_parameter('manual_workspace').value,
        node.get_parameter('auto_workspace').value,
        node.get_parameter('manual_map').value,
        node.get_parameter('auto_seed').value,
        node.get_parameter('auto_nav2_params').value,
    )
    node.load_map_yaml(
        Path(node.get_parameter('auto_workspace').value)
        / 'src'
        / 'mansions_of_ros'
        / 'map'
        / 'maze_map.yaml'
    )

    spin_thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
    spin_thread.start()
    shutdown_event = threading.Event()
    app = create_app(node, modes, web_dir, shutdown_event)
    config = uvicorn.Config(
        app,
        host='0.0.0.0',
        port=int(node.get_parameter('web_port').value),
    )
    server = uvicorn.Server(config)

    def shutdown_watcher() -> None:
        shutdown_event.wait()
        server.should_exit = True

    threading.Thread(target=shutdown_watcher, daemon=True).start()

    try:
        server.run()
    finally:
        modes.close()
        node.destroy_node()
        rclpy.shutdown()
