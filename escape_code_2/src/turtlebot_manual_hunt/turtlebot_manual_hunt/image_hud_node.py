#!/usr/bin/env python3
import json
import time

import cv2
import numpy as np
import rclpy
from cv_bridge import CvBridge
from rcl_interfaces.msg import SetParametersResult
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from std_msgs.msg import String


class ImageHud(Node):
    def __init__(self):
        super().__init__('manual_hunt_image_hud')

        self.declare_parameter('image_topic', '/image_monster_base')
        self.declare_parameter('output_topic', '/image_monster')
        self.declare_parameter('progress_topic', '/manual_hunt/progress')
        self.declare_parameter('target_kill_count', 3)
        self.declare_parameter('font_scale', 0.48)
        self.declare_parameter('font_thickness', 1)
        self.declare_parameter('margin_px', 10)
        self.declare_parameter('line_gap_px', 6)
        self.declare_parameter('box_alpha', 0.52)
        self.declare_parameter('anchor', 'top_left')
        self.declare_parameter('show_status', True)
        self.declare_parameter('clear_screen_enabled', True)
        self.declare_parameter('clear_screen_status', 'ESCAPED')
        self.declare_parameter('clear_screen_title', 'MISSION CLEAR')
        self.declare_parameter('clear_screen_subtitle', 'ESCAPED')
        self.declare_parameter('clear_screen_message', 'Return to the terminal and press q to quit.')
        self.declare_parameter('clear_screen_show_stats', True)
        self.declare_parameter('clear_screen_font_scale', 1.0)
        self.declare_parameter('clear_screen_font_thickness', 2)
        self.declare_parameter('clear_screen_bg_b', 0)
        self.declare_parameter('clear_screen_bg_g', 0)
        self.declare_parameter('clear_screen_bg_r', 0)

        self.image_topic = str(self.get_parameter('image_topic').value)
        self.output_topic = str(self.get_parameter('output_topic').value)
        self.progress_topic = str(self.get_parameter('progress_topic').value)
        self.target_kill_count = max(
            0,
            int(self.get_parameter('target_kill_count').value),
        )
        self.font_scale = max(0.2, float(self.get_parameter('font_scale').value))
        self.font_thickness = max(1, int(self.get_parameter('font_thickness').value))
        self.margin_px = max(0, int(self.get_parameter('margin_px').value))
        self.line_gap_px = max(0, int(self.get_parameter('line_gap_px').value))
        self.box_alpha = min(1.0, max(0.0, float(self.get_parameter('box_alpha').value)))
        self.anchor = str(self.get_parameter('anchor').value).strip().lower()
        self.show_status = bool(self.get_parameter('show_status').value)
        self.clear_screen_enabled = bool(
            self.get_parameter('clear_screen_enabled').value
        )
        self.clear_screen_status = str(
            self.get_parameter('clear_screen_status').value
        ).strip()
        self.clear_screen_title = str(self.get_parameter('clear_screen_title').value)
        self.clear_screen_subtitle = str(
            self.get_parameter('clear_screen_subtitle').value
        )
        self.clear_screen_message = str(
            self.get_parameter('clear_screen_message').value
        )
        self.clear_screen_show_stats = bool(
            self.get_parameter('clear_screen_show_stats').value
        )
        self.clear_screen_font_scale = max(
            0.2,
            float(self.get_parameter('clear_screen_font_scale').value),
        )
        self.clear_screen_font_thickness = max(
            1,
            int(self.get_parameter('clear_screen_font_thickness').value),
        )
        self.clear_screen_bg_color = (
            self._clamp_color(self.get_parameter('clear_screen_bg_b').value),
            self._clamp_color(self.get_parameter('clear_screen_bg_g').value),
            self._clamp_color(self.get_parameter('clear_screen_bg_r').value),
        )
        self.add_on_set_parameters_callback(self.on_parameter_update)

        self.bridge = CvBridge()
        self.kill_count = 0
        self.remaining = self.target_kill_count
        self.status = 'HUNTING'
        self.escape_message = ''
        self.last_attack_message = ''
        self.last_progress_wall_time = 0.0

        self.create_subscription(
            String,
            self.progress_topic,
            self.on_progress,
            10,
        )
        self.create_subscription(
            Image,
            self.image_topic,
            self.on_image,
            qos_profile_sensor_data,
        )
        self.pub = self.create_publisher(Image, self.output_topic, 10)
        self.get_logger().info(
            f'image HUD ready: image={self.image_topic}, '
            f'progress={self.progress_topic}, out={self.output_topic}, '
            f'clear_screen_enabled={self.clear_screen_enabled}, '
            f'clear_screen_status={self.clear_screen_status}'
        )

    def on_parameter_update(self, parameters):
        try:
            for parameter in parameters:
                name = parameter.name
                value = parameter.value
                if name == 'clear_screen_enabled':
                    self.clear_screen_enabled = bool(value)
                elif name == 'clear_screen_status':
                    self.clear_screen_status = str(value).strip()
                elif name == 'clear_screen_title':
                    self.clear_screen_title = str(value)
                elif name == 'clear_screen_subtitle':
                    self.clear_screen_subtitle = str(value)
                elif name == 'clear_screen_message':
                    self.clear_screen_message = str(value)
                elif name == 'clear_screen_show_stats':
                    self.clear_screen_show_stats = bool(value)
                elif name == 'clear_screen_font_scale':
                    self.clear_screen_font_scale = max(0.2, float(value))
                elif name == 'clear_screen_font_thickness':
                    self.clear_screen_font_thickness = max(1, int(value))
                elif name == 'clear_screen_bg_b':
                    self.clear_screen_bg_color = (
                        self._clamp_color(value),
                        self.clear_screen_bg_color[1],
                        self.clear_screen_bg_color[2],
                    )
                elif name == 'clear_screen_bg_g':
                    self.clear_screen_bg_color = (
                        self.clear_screen_bg_color[0],
                        self._clamp_color(value),
                        self.clear_screen_bg_color[2],
                    )
                elif name == 'clear_screen_bg_r':
                    self.clear_screen_bg_color = (
                        self.clear_screen_bg_color[0],
                        self.clear_screen_bg_color[1],
                        self._clamp_color(value),
                    )
            return SetParametersResult(successful=True)
        except Exception as exc:
            return SetParametersResult(successful=False, reason=str(exc))

    def on_progress(self, message: String) -> None:
        try:
            payload = json.loads(message.data)
        except json.JSONDecodeError as exc:
            self.get_logger().warn(f'ignored invalid hunt progress JSON: {exc}')
            return

        self.kill_count = int(payload.get('kill_count', self.kill_count))
        self.target_kill_count = int(
            payload.get('target_kill_count', self.target_kill_count)
        )
        self.remaining = int(
            payload.get(
                'remaining',
                max(0, self.target_kill_count - self.kill_count),
            )
        )
        self.status = str(payload.get('status', self.status))
        self.escape_message = str(payload.get('escape_message', self.escape_message))
        self.last_attack_message = str(
            payload.get('last_attack_message', self.last_attack_message)
        )
        self.last_progress_wall_time = time.monotonic()

    def on_image(self, message: Image) -> None:
        try:
            frame = self.bridge.imgmsg_to_cv2(message, desired_encoding='bgr8')
        except Exception as exc:
            self.get_logger().warn(f'failed to convert image for HUD: {exc}')
            return

        if self._clear_screen_active():
            frame = self._make_clear_screen(frame.shape)
        else:
            self._draw_hud(frame)

        out = self.bridge.cv2_to_imgmsg(frame, encoding='bgr8')
        out.header = message.header
        self.pub.publish(out)

    def _draw_hud(self, frame) -> None:
        height, width = frame.shape[:2]
        lines = [
            f'Kills: {self.kill_count} / {self.target_kill_count}',
            f'Left: {self.remaining}',
        ]
        if self.show_status:
            lines.append(f'Status: {self.status}')

        font = cv2.FONT_HERSHEY_SIMPLEX
        sizes = [
            cv2.getTextSize(line, font, self.font_scale, self.font_thickness)[0]
            for line in lines
        ]
        text_width = max(size[0] for size in sizes)
        text_height = sum(size[1] for size in sizes)
        box_width = text_width + self.margin_px * 2
        box_height = (
            text_height
            + self.margin_px * 2
            + self.line_gap_px * max(0, len(lines) - 1)
        )

        if self.anchor == 'top_right':
            x0 = max(0, width - box_width - self.margin_px)
        else:
            x0 = self.margin_px
        y0 = self.margin_px
        x1 = min(width - 1, x0 + box_width)
        y1 = min(height - 1, y0 + box_height)

        overlay = frame.copy()
        cv2.rectangle(overlay, (x0, y0), (x1, y1), (0, 0, 0), -1)
        cv2.addWeighted(overlay, self.box_alpha, frame, 1.0 - self.box_alpha, 0, frame)

        y = y0 + self.margin_px + sizes[0][1]
        for index, line in enumerate(lines):
            color = self._line_color(index)
            cv2.putText(
                frame,
                line,
                (x0 + self.margin_px, y),
                font,
                self.font_scale,
                color,
                self.font_thickness,
                cv2.LINE_AA,
            )
            if index + 1 < len(lines):
                y += sizes[index + 1][1] + self.line_gap_px

    def _make_clear_screen(self, shape):
        height, width = shape[:2]
        frame = np.full((height, width, 3), self.clear_screen_bg_color, dtype=np.uint8)
        font = cv2.FONT_HERSHEY_SIMPLEX

        subtitle = self.clear_screen_subtitle.strip() or self.status
        lines = [
            (self.clear_screen_title, self.clear_screen_font_scale, self.clear_screen_font_thickness, (80, 255, 120)),
            (subtitle, self.clear_screen_font_scale * 0.52, max(1, self.clear_screen_font_thickness - 1), (255, 255, 255)),
        ]
        if self.clear_screen_show_stats:
            lines.append((
                f'Kills: {self.kill_count} / {self.target_kill_count}',
                self.clear_screen_font_scale * 0.42,
                1,
                (180, 220, 255),
            ))
        if self.clear_screen_message.strip():
            lines.append((
                self.clear_screen_message.strip(),
                self.clear_screen_font_scale * 0.34,
                1,
                (190, 190, 190),
            ))

        fitted = []
        max_width = max(1, int(width * 0.88))
        for text, scale, thickness, color in lines:
            fitted_scale = self._fit_text_scale(text, font, scale, thickness, max_width)
            size, baseline = cv2.getTextSize(text, font, fitted_scale, thickness)
            fitted.append((text, fitted_scale, thickness, color, size, baseline))

        line_gap = max(4, int(height * 0.05))
        total_height = sum(item[4][1] for item in fitted)
        total_height += line_gap * max(0, len(fitted) - 1)
        y = max(0, (height - total_height) // 2)

        for text, scale, thickness, color, size, baseline in fitted:
            text_width, text_height = size
            x = max(0, (width - text_width) // 2)
            y += text_height
            cv2.putText(
                frame,
                text,
                (x, y),
                font,
                scale,
                color,
                thickness,
                cv2.LINE_AA,
            )
            y += line_gap

        return frame

    def _clear_screen_active(self) -> bool:
        if not self.clear_screen_enabled:
            return False
        return self.status.strip() == self.clear_screen_status

    def _fit_text_scale(self, text, font, scale, thickness, max_width):
        fitted = max(0.1, float(scale))
        while fitted > 0.1:
            size = cv2.getTextSize(text, font, fitted, thickness)[0]
            if size[0] <= max_width:
                return fitted
            fitted *= 0.9
        return fitted

    def _line_color(self, index: int):
        if index == 0:
            return (60, 230, 255)
        if index == 1:
            return (120, 255, 140)
        if self.status == 'TARGET_REACHED':
            return (80, 255, 80)
        if self.status == 'ESCAPE_PENDING':
            return (80, 190, 255)
        if self.status == 'ESCAPED':
            return (80, 255, 120)
        return (255, 255, 255)

    def _clamp_color(self, value) -> int:
        return min(255, max(0, int(value)))


def main(args=None):
    rclpy.init(args=args)
    node = ImageHud()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
