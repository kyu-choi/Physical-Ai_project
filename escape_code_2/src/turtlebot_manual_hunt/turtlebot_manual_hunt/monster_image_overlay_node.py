#!/usr/bin/env python3
import glob
import json
import math
import os
from typing import List, Optional, Tuple

import cv2
import numpy as np
import rclpy
import tf2_ros
import yaml
from ament_index_python.packages import get_package_share_directory
from cv_bridge import CvBridge
from rclpy.duration import Duration
from rclpy.node import Node
from rcl_interfaces.msg import SetParametersResult
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import CameraInfo, Image
from std_msgs.msg import String


def qrot(q, p):
    qx, qy, qz, qw = q
    x, y, z = p
    n = math.sqrt(qx*qx + qy*qy + qz*qz + qw*qw)
    if n <= 1e-12:
        return p
    qx, qy, qz, qw = qx/n, qy/n, qz/n, qw/n
    xx, yy, zz = qx*qx, qy*qy, qz*qz
    xy, xz, yz = qx*qy, qx*qz, qy*qz
    wx, wy, wz = qw*qx, qw*qy, qw*qz
    return (
        (1 - 2*(yy+zz))*x + 2*(xy-wz)*y + 2*(xz+wy)*z,
        2*(xy+wz)*x + (1 - 2*(xx+zz))*y + 2*(yz-wx)*z,
        2*(xz-wy)*x + 2*(yz+wx)*y + (1 - 2*(xx+yy))*z,
    )


Point2 = Tuple[float, float]


class OverlayOccupancyMap:
    """Small ROS map_server YAML + PGM reader for image overlay occlusion checks."""

    def __init__(self, map_yaml: str, logger):
        self.map_yaml = map_yaml
        self.logger = logger
        self.image_path = ''
        self.resolution = 0.05
        self.origin = (0.0, 0.0, 0.0)
        self.negate = 0
        self.occupied_thresh = 0.65
        self.free_thresh = 0.25
        self.width = 0
        self.height = 0
        self.pixels = []
        self._load()

    def _load(self):
        with open(self.map_yaml, 'r', encoding='utf-8') as stream:
            data = yaml.safe_load(stream) or {}
        if not isinstance(data, dict):
            raise ValueError(f'Map yaml must contain a YAML map: {self.map_yaml}')

        image_value = str(data.get('image', '')).strip()
        if not image_value:
            raise ValueError(f'Map yaml has no image field: {self.map_yaml}')

        self.image_path = image_value
        if not os.path.isabs(self.image_path):
            self.image_path = os.path.join(os.path.dirname(self.map_yaml), self.image_path)

        self.resolution = float(data.get('resolution', self.resolution))
        origin = data.get('origin', list(self.origin))
        if not isinstance(origin, list) or len(origin) < 2:
            raise ValueError(f'Map yaml origin must be [x, y, yaw]: {self.map_yaml}')
        self.origin = (
            float(origin[0]),
            float(origin[1]),
            float(origin[2]) if len(origin) > 2 else 0.0,
        )
        self.negate = int(data.get('negate', self.negate))
        self.occupied_thresh = float(data.get('occupied_thresh', self.occupied_thresh))
        self.free_thresh = float(data.get('free_thresh', self.free_thresh))
        self.width, self.height, self.pixels = self._read_pgm(self.image_path)
        if self.resolution <= 0.0:
            raise ValueError('Map resolution must be positive.')
        self.logger.info(
            f'Loaded overlay occlusion map: {self.map_yaml} '
            f'({self.width}x{self.height}, resolution={self.resolution:.3f}m)'
        )

    def _read_token(self, data: bytes, index: int) -> Tuple[str, int]:
        length = len(data)
        while index < length:
            value = data[index]
            if value in b' \t\r\n':
                index += 1
                continue
            if value == ord('#'):
                while index < length and data[index] not in b'\r\n':
                    index += 1
                continue
            break

        start = index
        while index < length and data[index] not in b' \t\r\n':
            index += 1
        return data[start:index].decode('ascii'), index

    def _read_pgm(self, image_path: str) -> Tuple[int, int, list]:
        with open(image_path, 'rb') as stream:
            data = stream.read()
        index = 0
        magic, index = self._read_token(data, index)
        width_text, index = self._read_token(data, index)
        height_text, index = self._read_token(data, index)
        max_value_text, index = self._read_token(data, index)
        width = int(width_text)
        height = int(height_text)
        max_value = int(max_value_text)
        if max_value <= 0 or max_value > 255:
            raise ValueError(f'Only 8-bit PGM maps are supported: {image_path}')

        if magic == 'P5':
            while index < len(data) and data[index] in b' \t\r\n':
                index += 1
            pixels = list(data[index:index + width * height])
        elif magic == 'P2':
            pixels = []
            for _ in range(width * height):
                token, index = self._read_token(data, index)
                pixels.append(int(token))
        else:
            raise ValueError(f'Unsupported PGM format {magic}: {image_path}')

        if len(pixels) != width * height:
            raise ValueError(f'PGM data size mismatch: expected {width * height}, got {len(pixels)}')
        return width, height, pixels

    def world_to_map(self, x: float, y: float) -> Optional[Tuple[int, int]]:
        origin_x, origin_y, _ = self.origin
        mx = int(math.floor((x - origin_x) / self.resolution))
        my_ros = int(math.floor((y - origin_y) / self.resolution))
        if mx < 0 or my_ros < 0 or mx >= self.width or my_ros >= self.height:
            return None
        row = self.height - 1 - my_ros
        return mx, row

    def _pixel(self, mx: int, row: int) -> int:
        return self.pixels[row * self.width + mx]

    def occupancy_probability(self, mx: int, row: int) -> float:
        pixel = self._pixel(mx, row)
        if self.negate:
            return float(pixel) / 255.0
        return (255.0 - float(pixel)) / 255.0

    def is_unknown_cell(self, mx: int, row: int) -> bool:
        return abs(self._pixel(mx, row) - 205) <= 1

    def is_free_cell(self, mx: int, row: int, unknown_is_blocked: bool) -> bool:
        if mx < 0 or row < 0 or mx >= self.width or row >= self.height:
            return False
        if unknown_is_blocked and self.is_unknown_cell(mx, row):
            return False
        probability = self.occupancy_probability(mx, row)
        if probability >= self.occupied_thresh:
            return False
        if unknown_is_blocked and probability > self.free_thresh:
            return False
        return True


class MonsterImageOverlay(Node):
    def __init__(self):
        super().__init__('monster_image_overlay_node')
        self.declare_parameter('config_file', '')
        cfg = self._load_config(str(self.get_parameter('config_file').value))

        def declare(name, default):
            self.declare_parameter(name, cfg.get(name, default))
            return self.get_parameter(name).value

        self.image_topic = str(declare('image_topic', '/image_raw'))
        self.camera_info_topic = str(declare('camera_info_topic', '/camera_info'))
        self.state_topic = str(declare('state_topic', '/virtual_monster_states'))
        self.output_topic = str(declare('output_topic', '/image_monster_base'))
        self.camera_frame = str(declare('camera_frame', 'camera')).strip()
        self.projection_model = str(declare('projection_model', 'x_forward')).strip().lower()
        self.fallback_fov = float(declare('fallback_horizontal_fov_deg', 60.0))
        self.min_depth = float(declare('min_depth', 0.10))
        self.max_depth = float(declare('max_depth', 8.0))
        self.near_overlay_guard_enabled = bool(declare('near_overlay_guard_enabled', True))
        self.near_overlay_skip_distance = float(declare('near_overlay_skip_distance', 0.50))
        self.near_overlay_skip_depth = float(declare('near_overlay_skip_depth', 0.35))
        self.near_overlay_skip_clearance = float(declare('near_overlay_skip_clearance', 0.20))
        self.max_sprite_screen_ratio = float(declare('max_sprite_screen_ratio', 0.65))
        self.raw_sprite_skip_screen_ratio = float(declare('raw_sprite_skip_screen_ratio', 1.60))
        self.sprite_anchor_mode = str(declare('sprite_anchor_mode', 'ground')).strip().lower()
        self.max_state_age = float(declare('max_state_age_sec', 1.0))
        self.tf_timeout = float(declare('tf_timeout_sec', 0.05))
        self.sprite_path = str(declare('sprite_path', 'assets/monster.png'))
        self.sprite_sequence_enabled = bool(declare('sprite_sequence_enabled', True))
        self.sprite_sequence_dir = str(declare('sprite_sequence_dir', 'assets/monster_idle'))
        self.sprite_sequence_pattern = str(declare('sprite_sequence_pattern', 'monster_*.png'))
        self.sprite_sequence_fps = float(declare('sprite_sequence_fps', 6.0))
        self.sprite_alpha = float(declare('sprite_alpha', 0.95))
        self.escape_sprite_path = str(declare('escape_sprite_path', 'assets/escape_portal.png'))
        self.escape_sprite_alpha = float(declare('escape_sprite_alpha', self.sprite_alpha))
        self.sprite_min_px = int(declare('sprite_min_px', 20))
        self.sprite_max_px = int(declare('sprite_max_px', 220))
        self.sprite_width_scale = float(declare('sprite_width_scale', 1.6))
        self.sprite_height_scale = float(declare('sprite_height_scale', 1.25))
        self.publish_passthrough = bool(declare('publish_passthrough_when_empty', True))
        self.debug_draw_bbox = bool(declare('debug_draw_bbox', False))
        self.debug_skip_reasons = bool(declare('debug_skip_reasons', False))
        self.debug_overlay_summary = bool(declare('debug_overlay_summary', False))
        self.ground_anchor_fallback_to_center = bool(declare('ground_anchor_fallback_to_center', True))
        self.clamp_sprite_to_screen = bool(declare('clamp_sprite_to_screen', True))
        self.occlusion_enabled = bool(declare('occlusion_enabled', True))
        self.map_yaml = self._resolve(str(declare('map_yaml', 'maps/slam_map.yaml')))
        self.unknown_is_blocked = bool(declare('unknown_is_blocked', True))
        self.occlusion_check_step = float(declare('occlusion_check_step', 0.04))
        self.occlusion_map = None
        self.last_occlusion_fail = ''
        if self.occlusion_enabled:
            try:
                self.occlusion_map = OverlayOccupancyMap(self.map_yaml, self.get_logger())
            except Exception as e:
                self.get_logger().warn(f'overlay occlusion disabled: failed to load map {self.map_yaml}: {e}')
                self.occlusion_enabled = False

        if self.near_overlay_skip_distance < 0.0:
            self.near_overlay_skip_distance = 0.0
        if self.near_overlay_skip_depth < 0.0:
            self.near_overlay_skip_depth = 0.0
        if self.near_overlay_skip_clearance < 0.0:
            self.near_overlay_skip_clearance = 0.0
        self.max_sprite_screen_ratio = max(0.05, min(1.0, self.max_sprite_screen_ratio))
        self.raw_sprite_skip_screen_ratio = max(0.10, self.raw_sprite_skip_screen_ratio)
        if self.sprite_anchor_mode not in ('center', 'ground'):
            self.warn_throttle('anchor_mode', f'unknown sprite_anchor_mode={self.sprite_anchor_mode}; using ground')
            self.sprite_anchor_mode = 'ground'

        self.bridge = CvBridge()
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        self.camera_info: Optional[CameraInfo] = None
        self.monsters = []
        self.state_frame = ''
        self.last_state_time: Optional[Time] = None
        self.last_warn = {}
        self.add_on_set_parameters_callback(self.on_param_update)
        self.sprite_frames = self._load_sprite_sequence(
            self.sprite_sequence_dir,
            self.sprite_sequence_pattern,
        ) if self.sprite_sequence_enabled else []
        self.sprite = self.sprite_frames[0] if self.sprite_frames else self._load_sprite(self.sprite_path)
        self.escape_sprite = self._load_sprite(self.escape_sprite_path)
        if self.sprite_sequence_enabled and self.sprite_frames:
            self.get_logger().info(
                f'loaded sprite sequence: dir={self._resolve(self.sprite_sequence_dir)}, '
                f'pattern={self.sprite_sequence_pattern}, frames={len(self.sprite_frames)}, '
                f'fps={self.sprite_sequence_fps:.2f}'
            )

        self.create_subscription(Image, self.image_topic, self.on_image, qos_profile_sensor_data)
        self.create_subscription(CameraInfo, self.camera_info_topic, self.on_camera_info, qos_profile_sensor_data)
        self.create_subscription(String, self.state_topic, self.on_state, 10)
        self.pub = self.create_publisher(Image, self.output_topic, 10)
        self.get_logger().info(
            f'ready: image={self.image_topic}, info={self.camera_info_topic}, states={self.state_topic}, '
            f'out={self.output_topic}, frame={self.camera_frame}, occlusion={self.occlusion_enabled}, '
            f'near_guard={self.near_overlay_guard_enabled}, debug_skip={self.debug_skip_reasons}, '
            f'anchor={self.sprite_anchor_mode}, ground_fallback={self.ground_anchor_fallback_to_center}, '
            f'clamp={self.clamp_sprite_to_screen}, sequence_frames={len(self.sprite_frames)}'
        )

    def _resolve(self, path: str) -> str:
        path = path.strip()
        if not path:
            return ''
        if os.path.isabs(path):
            return path
        return os.path.join(get_package_share_directory('turtlebot_manual_hunt'), path)

    def _load_config(self, path: str):
        path = self._resolve(path)
        if not path or not os.path.exists(path):
            return {}
        with open(path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f) or {}
        return data if isinstance(data, dict) else {}

    def _normalize_sprite(self, image):
        if image is None:
            return None
        if image.ndim == 2:
            return cv2.cvtColor(image, cv2.COLOR_GRAY2BGRA)
        if image.shape[2] == 3:
            return np.dstack([image, np.full(image.shape[:2], 255, dtype=np.uint8)])
        if image.shape[2] == 4:
            return image
        return None

    def _load_sprite_sequence(self, directory: str, pattern: str) -> List[np.ndarray]:
        directory = self._resolve(directory)
        pattern = pattern.strip() or 'monster_*.png'
        if not directory or not os.path.isdir(directory):
            return []
        paths = sorted(glob.glob(os.path.join(directory, pattern)))
        frames = []
        for path in paths:
            image = self._normalize_sprite(cv2.imread(path, cv2.IMREAD_UNCHANGED))
            if image is None:
                self.get_logger().warn(f'sprite frame skipped: {path}')
                continue
            frames.append(image)
        return frames

    def _current_sprite(self, object_type='monster'):
        if object_type == 'escape':
            return self.escape_sprite
        if not self.sprite_frames:
            return self.sprite
        fps = max(0.1, self.sprite_sequence_fps)
        now_sec = self.get_clock().now().nanoseconds * 1.0e-9
        index = int(math.floor(now_sec * fps)) % len(self.sprite_frames)
        return self.sprite_frames[index]

    def _reload_sprite_assets(self):
        self.sprite_frames = self._load_sprite_sequence(
            self.sprite_sequence_dir,
            self.sprite_sequence_pattern,
        ) if self.sprite_sequence_enabled else []
        self.sprite = self.sprite_frames[0] if self.sprite_frames else self._load_sprite(self.sprite_path)
        self.escape_sprite = self._load_sprite(self.escape_sprite_path)
        self.get_logger().info(
            f'reloaded sprite assets: sequence_enabled={self.sprite_sequence_enabled}, '
            f'frames={len(self.sprite_frames)}, fallback={self._resolve(self.sprite_path)}'
        )

    def _load_sprite(self, path: str):
        path = self._resolve(path)
        im = self._normalize_sprite(cv2.imread(path, cv2.IMREAD_UNCHANGED)) if path else None
        if im is not None:
            return im
        self.get_logger().warn(f'sprite not found, using generated sprite: {path}')
        im = np.zeros((160, 160, 4), dtype=np.uint8)
        cv2.circle(im, (80, 85), 55, (35, 80, 230, 255), -1, lineType=cv2.LINE_AA)
        cv2.circle(im, (58, 70), 13, (255, 255, 255, 255), -1, lineType=cv2.LINE_AA)
        cv2.circle(im, (102, 70), 13, (255, 255, 255, 255), -1, lineType=cv2.LINE_AA)
        cv2.circle(im, (58, 70), 6, (0, 0, 0, 255), -1, lineType=cv2.LINE_AA)
        cv2.circle(im, (102, 70), 6, (0, 0, 0, 255), -1, lineType=cv2.LINE_AA)
        cv2.ellipse(im, (80, 105), (25, 14), 0, 0, 180, (0, 0, 0, 255), 4, lineType=cv2.LINE_AA)
        return im

    def warn_throttle(self, key, msg, sec=3.0):
        now = self.get_clock().now()
        prev = self.last_warn.get(key)
        if prev is None or (now - prev).nanoseconds * 1e-9 >= sec:
            self.get_logger().warn(msg)
            self.last_warn[key] = now

    def debug_skip(self, reason, detail='', sec=1.0):
        if not self.debug_skip_reasons:
            return
        suffix = f': {detail}' if detail else ''
        self.warn_throttle(f'skip_{reason}', f'overlay skip[{reason}]{suffix}', sec=sec)

    def debug_summary(self, detail='', sec=1.0):
        if not self.debug_overlay_summary:
            return
        self.warn_throttle('overlay_summary', f'overlay summary: {detail}', sec=sec)

    def on_param_update(self, params):
        reload_sprite_assets = False
        for param in params:
            name = param.name
            value = param.value
            try:
                if name == 'debug_skip_reasons':
                    self.debug_skip_reasons = bool(value)
                elif name == 'debug_overlay_summary':
                    self.debug_overlay_summary = bool(value)
                elif name == 'near_overlay_guard_enabled':
                    self.near_overlay_guard_enabled = bool(value)
                elif name == 'near_overlay_skip_distance':
                    self.near_overlay_skip_distance = max(0.0, float(value))
                elif name == 'near_overlay_skip_depth':
                    self.near_overlay_skip_depth = max(0.0, float(value))
                elif name == 'near_overlay_skip_clearance':
                    self.near_overlay_skip_clearance = max(0.0, float(value))
                elif name == 'max_sprite_screen_ratio':
                    self.max_sprite_screen_ratio = max(0.05, min(1.0, float(value)))
                elif name == 'raw_sprite_skip_screen_ratio':
                    self.raw_sprite_skip_screen_ratio = max(0.10, float(value))
                elif name == 'sprite_max_px':
                    self.sprite_max_px = max(1, int(value))
                elif name == 'sprite_min_px':
                    self.sprite_min_px = max(1, int(value))
                elif name == 'sprite_width_scale':
                    self.sprite_width_scale = max(0.01, float(value))
                elif name == 'sprite_height_scale':
                    self.sprite_height_scale = max(0.01, float(value))
                elif name == 'sprite_sequence_fps':
                    self.sprite_sequence_fps = max(0.1, float(value))
                elif name == 'sprite_sequence_enabled':
                    self.sprite_sequence_enabled = bool(value)
                    reload_sprite_assets = True
                elif name == 'sprite_sequence_dir':
                    self.sprite_sequence_dir = str(value)
                    reload_sprite_assets = True
                elif name == 'sprite_sequence_pattern':
                    self.sprite_sequence_pattern = str(value)
                    reload_sprite_assets = True
                elif name == 'sprite_path':
                    self.sprite_path = str(value)
                    reload_sprite_assets = True
                elif name == 'escape_sprite_path':
                    self.escape_sprite_path = str(value)
                    reload_sprite_assets = True
                elif name == 'escape_sprite_alpha':
                    self.escape_sprite_alpha = max(0.0, min(1.0, float(value)))
                elif name == 'min_depth':
                    self.min_depth = max(0.001, float(value))
                elif name == 'max_depth':
                    self.max_depth = max(self.min_depth, float(value))
                elif name == 'sprite_anchor_mode':
                    mode = str(value).strip().lower()
                    if mode in ('center', 'ground'):
                        self.sprite_anchor_mode = mode
                elif name == 'ground_anchor_fallback_to_center':
                    self.ground_anchor_fallback_to_center = bool(value)
                elif name == 'clamp_sprite_to_screen':
                    self.clamp_sprite_to_screen = bool(value)
            except Exception as exc:
                return SetParametersResult(successful=False, reason=f'failed to update {name}: {exc}')
        if reload_sprite_assets:
            try:
                self._reload_sprite_assets()
            except Exception as exc:
                return SetParametersResult(successful=False, reason=f'failed to reload sprite assets: {exc}')
        return SetParametersResult(successful=True)

    def on_camera_info(self, msg):
        self.camera_info = msg

    def on_state(self, msg):
        try:
            data = json.loads(msg.data)
        except Exception as e:
            self.warn_throttle('json', f'invalid monster state json: {e}')
            return
        self.state_frame = str(data.get('frame_id', '')).strip()
        mons = []
        object_entries = data.get('objects')
        if not isinstance(object_entries, list):
            object_entries = data.get('monsters', [])
        for m in object_entries:
            if not isinstance(m, dict) or not bool(m.get('alive', True)):
                continue
            try:
                object_type = str(m.get('type', 'monster')).strip().lower()
                if object_type not in ('monster', 'escape'):
                    object_type = 'monster'
                mons.append({
                    'name': str(m.get('name', object_type)),
                    'type': object_type,
                    'x': float(m['x']),
                    'y': float(m['y']),
                    'radius': max(0.03, float(m.get('radius', 0.30))),
                    'height': max(0.05, float(m.get('height', 0.60))),
                })
            except Exception:
                pass
        self.monsters = mons
        self.last_state_time = self.get_clock().now()

    def state_fresh(self):
        if self.last_state_time is None:
            return False
        if self.max_state_age <= 0:
            return True
        return (self.get_clock().now() - self.last_state_time).nanoseconds * 1e-9 <= self.max_state_age

    def intrinsics(self, w, h):
        if self.camera_info is not None and self.camera_info.k[0] > 0 and self.camera_info.k[4] > 0:
            k = self.camera_info.k
            return float(k[0]), float(k[4]), float(k[2]), float(k[5])
        fov = math.radians(max(1.0, min(179.0, self.fallback_fov)))
        fx = w / (2.0 * math.tan(fov * 0.5))
        return fx, fx, w * 0.5, h * 0.5

    def transform_point(self, tf, p):
        q = tf.transform.rotation
        t = tf.transform.translation
        x, y, z = qrot((q.x, q.y, q.z, q.w), p)
        return x + t.x, y + t.y, z + t.z

    def project(self, p, intr):
        fx, fy, cx, cy = intr
        x, y, z = p
        if self.projection_model == 'optical':
            depth = z
            if depth <= self.min_depth:
                return None
            return cx + fx*x/depth, cy + fy*y/depth, depth
        depth = x
        if depth <= self.min_depth:
            return None
        return cx - fx*y/depth, cy - fy*z/depth, depth

    def _should_apply_occlusion(self):
        return self.occlusion_enabled and self.occlusion_map is not None

    def _should_apply_near_guard(self):
        return self.near_overlay_guard_enabled

    def _distance(self, first: Point2, second: Point2) -> float:
        return math.hypot(first[0] - second[0], first[1] - second[1])

    def _has_line_of_sight(self, start: Point2, end: Point2) -> bool:
        self.last_occlusion_fail = ''
        if not self._should_apply_occlusion():
            return True

        distance = self._distance(start, end)
        if distance <= 1.0e-9:
            return True

        step = max(0.01, self.occlusion_check_step)
        steps = max(1, int(math.ceil(distance / step)))
        # Do not test the camera and monster endpoint cells themselves. AMCL/map
        # discretization can place those endpoints close to obstacle boundaries.
        # The purpose here is only to reject monsters hidden by intervening walls.
        for index in range(1, steps):
            ratio = float(index) / float(steps)
            x = start[0] + (end[0] - start[0]) * ratio
            y = start[1] + (end[1] - start[1]) * ratio
            cell = self.occlusion_map.world_to_map(x, y)
            if cell is None:
                self.last_occlusion_fail = f'out_of_map sample=({x:.3f},{y:.3f}) index={index}/{steps}'
                return False
            mx, row = cell
            if not self.occlusion_map.is_free_cell(mx, row, self.unknown_is_blocked):
                pixel = self.occlusion_map._pixel(mx, row)
                prob = self.occlusion_map.occupancy_probability(mx, row)
                unknown = self.occlusion_map.is_unknown_cell(mx, row)
                self.last_occlusion_fail = (
                    f'blocked sample=({x:.3f},{y:.3f}) cell=({mx},{row}) '
                    f'pixel={pixel} occ={prob:.2f} unknown={unknown} index={index}/{steps}'
                )
                return False
        return True

    def _lookup_camera_xy_in_state_frame(self, cam_frame: str) -> Optional[Point2]:
        if not self._should_apply_occlusion():
            return None
        try:
            tf_state_from_camera = self.tf_buffer.lookup_transform(
                self.state_frame,
                cam_frame,
                Time(),
                timeout=Duration(seconds=self.tf_timeout),
            )
            camera_xyz = self.transform_point(tf_state_from_camera, (0.0, 0.0, 0.0))
            return float(camera_xyz[0]), float(camera_xyz[1])
        except Exception as e:
            self.warn_throttle('occ_tf', f'overlay occlusion waiting for TF {self.state_frame} -> {cam_frame}: {e}')
            return None

    def on_image(self, msg):
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        except Exception as e:
            self.warn_throttle('cv_in', f'image convert failed: {e}')
            return
        out = frame.copy()
        h, w = out.shape[:2]
        count = 0
        cam_frame = self.camera_frame or (self.camera_info.header.frame_id if self.camera_info else msg.header.frame_id)
        if cam_frame and self.state_frame and self.state_fresh() and self.monsters:
            self.debug_summary(
                f'image=({w},{h}) monsters={len(self.monsters)} cam_frame={cam_frame} state_frame={self.state_frame} '
                f'near_guard={self.near_overlay_guard_enabled} occlusion={self._should_apply_occlusion()} '
                f'anchor={self.sprite_anchor_mode}'
            )
            try:
                tf = self.tf_buffer.lookup_transform(cam_frame, self.state_frame, Time(), timeout=Duration(seconds=self.tf_timeout))
                needs_camera_xy = self._should_apply_occlusion() or self._should_apply_near_guard()
                camera_xy = self._lookup_camera_xy_in_state_frame(cam_frame) if needs_camera_xy else None
                if self._should_apply_occlusion() and camera_xy is None:
                    self.debug_skip('occlusion_tf', f'state_frame={self.state_frame}, cam_frame={cam_frame}')
                    boxes = []
                else:
                    intr = self.intrinsics(w, h)
                    boxes = []
                    for m in self.monsters:
                        monster_xy = (m['x'], m['y'])
                        center_distance_2d = None
                        if camera_xy is not None:
                            center_distance_2d = self._distance(camera_xy, monster_xy)
                            if self._should_apply_occlusion() and not self._has_line_of_sight(camera_xy, monster_xy):
                                self.debug_skip('occlusion', f"{m['name']} camera_xy=({camera_xy[0]:.3f},{camera_xy[1]:.3f}) monster_xy=({monster_xy[0]:.3f},{monster_xy[1]:.3f}) {self.last_occlusion_fail}")
                                continue
                            # When the virtual object overlaps the TurtleBot/camera, the perspective
                            # projection becomes unstable and the sprite can jump upward or cover the
                            # image. Use both center distance and estimated surface clearance because
                            # the monster radius can already be inside the camera even when the center
                            # still looks moderately far away.
                            if self._should_apply_near_guard():
                                if center_distance_2d < self.near_overlay_skip_distance:
                                    self.debug_skip('near_distance', f"{m['name']} dist={center_distance_2d:.3f} limit={self.near_overlay_skip_distance:.3f}")
                                    continue
                                if center_distance_2d - m['radius'] < self.near_overlay_skip_clearance:
                                    self.debug_skip('near_clearance', f"{m['name']} clearance={center_distance_2d - m['radius']:.3f} limit={self.near_overlay_skip_clearance:.3f}")
                                    continue
                        center = self.transform_point(tf, (m['x'], m['y'], m['height'] * 0.5))
                        uv = self.project(center, intr)
                        if uv is None:
                            self.debug_skip('center_projection', f"{m['name']} center_camera=({center[0]:.3f},{center[1]:.3f},{center[2]:.3f}) min_depth={self.min_depth:.3f}")
                            continue
                        u, v, d = uv
                        if d > self.max_depth:
                            self.debug_skip('max_depth', f"{m['name']} depth={d:.3f} max_depth={self.max_depth:.3f}")
                            continue
                        if self._should_apply_near_guard() and d < self.near_overlay_skip_depth:
                            self.debug_skip('near_depth', f"{m['name']} depth={d:.3f} limit={self.near_overlay_skip_depth:.3f}")
                            continue
                        fx, fy = intr[0], intr[1]
                        raw_bw = fx * (2*m['radius']) / d * self.sprite_width_scale
                        raw_bh = fy * m['height'] / d * self.sprite_height_scale
                        # Check the pre-clamped size too. Otherwise a monster that would occupy a
                        # huge part of the image can be reduced to sprite_max_px and still pass the
                        # screen-ratio guard, which looks like an unnatural upward jump.
                        if self._should_apply_near_guard() and (
                            raw_bw > w * self.raw_sprite_skip_screen_ratio
                            or raw_bh > h * self.raw_sprite_skip_screen_ratio
                        ):
                            self.debug_skip('raw_size', f"{m['name']} raw=({raw_bw:.1f},{raw_bh:.1f}) image=({w},{h}) ratio={self.raw_sprite_skip_screen_ratio:.2f}")
                            continue
                        bw = max(self.sprite_min_px, min(self.sprite_max_px, raw_bw))
                        bh = max(self.sprite_min_px, min(self.sprite_max_px, raw_bh))
                        if self._should_apply_near_guard() and (bw > w * self.max_sprite_screen_ratio or bh > h * self.max_sprite_screen_ratio):
                            self.debug_skip('final_size', f"{m['name']} size=({bw:.1f},{bh:.1f}) image=({w},{h}) ratio={self.max_sprite_screen_ratio:.2f}")
                            continue
                        x0 = int(round(u - bw/2))
                        if self.sprite_anchor_mode == 'ground':
                            base = self.transform_point(tf, (m['x'], m['y'], 0.0))
                            base_uv = self.project(base, intr)
                            if base_uv is None:
                                if self.ground_anchor_fallback_to_center:
                                    self.debug_skip('ground_projection_fallback', f"{m['name']} base_camera=({base[0]:.3f},{base[1]:.3f},{base[2]:.3f}); using center anchor")
                                    y0 = int(round(v - bh/2))
                                else:
                                    self.debug_skip('ground_projection', f"{m['name']} base_camera=({base[0]:.3f},{base[1]:.3f},{base[2]:.3f}) min_depth={self.min_depth:.3f}")
                                    continue
                            else:
                                _, base_v, _ = base_uv
                                y0 = int(round(base_v - bh))
                        else:
                            y0 = int(round(v - bh/2))

                        if self.clamp_sprite_to_screen:
                            if y0 + bh < 0 or y0 >= h:
                                old_y0 = y0
                                y0 = int(max(0, min(max(0, h - int(round(bh))), y0)))
                                self.debug_skip('vertical_clamp', f"{m['name']} y0={old_y0}-> {y0}, bh={int(round(bh))}, image_h={h}")
                        if x0 + bw < 0 or x0 >= w:
                            self.debug_skip('bbox_out_x', f"{m['name']} bbox=({x0},{y0},{int(round(bw))},{int(round(bh))}) image=({w},{h}) depth={d:.3f}")
                            continue
                        if y0 + bh < 0 or y0 >= h:
                            self.debug_skip('bbox_out_y', f"{m['name']} bbox=({x0},{y0},{int(round(bw))},{int(round(bh))}) image=({w},{h}) depth={d:.3f}")
                            continue
                        boxes.append((d, x0, y0, int(round(bw)), int(round(bh)), m['name'], m.get('type', 'monster')))
                for d, x0, y0, bw, bh, name, object_type in sorted(boxes, reverse=True):
                    self.blend(out, x0, y0, bw, bh, object_type)
                    if self.debug_draw_bbox:
                        cv2.rectangle(out, (x0, y0), (x0+bw, y0+bh), (0,255,255), 2)
                    count += 1
            except Exception as e:
                self.warn_throttle('tf', f'overlay skipped: TF {self.state_frame} -> {cam_frame}: {e}')
        else:
            reasons = []
            if not cam_frame:
                reasons.append('no_camera_frame')
            if not self.state_frame:
                reasons.append('no_state_frame')
            elif not self.state_fresh():
                reasons.append('stale_state')
            if not self.monsters:
                reasons.append('no_alive_monsters')
            reason_text = ','.join(reasons) if reasons else 'unknown'
            self.debug_skip('precondition', reason_text, sec=1.0)
            if not self.state_frame or not self.state_fresh():
                self.warn_throttle('state', 'waiting for fresh /virtual_monster_states')
        if count == 0 and not self.publish_passthrough:
            return
        try:
            out_msg = self.bridge.cv2_to_imgmsg(out, encoding='bgr8')
            out_msg.header = msg.header
            self.pub.publish(out_msg)
        except Exception as e:
            self.warn_throttle('cv_out', f'image publish failed: {e}')

    def blend(self, img, x, y, bw, bh, object_type='monster'):
        ih, iw = img.shape[:2]
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(iw, x+bw), min(ih, y+bh)
        if x0 >= x1 or y0 >= y1:
            return
        sp = cv2.resize(self._current_sprite(object_type), (bw, bh), interpolation=cv2.INTER_AREA)
        sx0, sy0 = x0-x, y0-y
        roi = sp[sy0:sy0+(y1-y0), sx0:sx0+(x1-x0)]
        object_alpha = self.escape_sprite_alpha if object_type == 'escape' else self.sprite_alpha
        alpha = (roi[:, :, 3:4].astype(np.float32) / 255.0) * max(0.0, min(1.0, object_alpha))
        fg = roi[:, :, :3].astype(np.float32)
        bg = img[y0:y1, x0:x1].astype(np.float32)
        img[y0:y1, x0:x1] = np.clip(fg*alpha + bg*(1-alpha), 0, 255).astype(np.uint8)


def main(args=None):
    rclpy.init(args=args)
    node = MonsterImageOverlay()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
