import os
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional


class ModeManager:
    def __init__(
        self,
        manual_workspace: str,
        auto_workspace: str,
        manual_map: str,
        auto_seed: int,
        auto_nav2_params: str = '',
    ) -> None:
        self.manual_workspace = Path(manual_workspace).expanduser().resolve()
        self.auto_workspace = Path(auto_workspace).expanduser().resolve()
        self.manual_map = str(Path(manual_map).expanduser().resolve()) if manual_map else ''
        self.auto_seed = int(auto_seed)
        self.auto_nav2_params = (
            str(Path(auto_nav2_params).expanduser().resolve()) if auto_nav2_params else ''
        )
        self.default_auto_nav2_params = (
            self.auto_workspace
            / 'src'
            / 'mansions_of_ros'
            / 'config'
            / 'burger.yaml'
        )
        self._lock = threading.Lock()
        self._process: Optional[subprocess.Popen] = None
        self._mode = 'idle'
        self._last_error = ''
        self._auto_ready = False

    def status(self) -> dict:
        with self._lock:
            self._refresh_locked()
            return {
                'mode': self._mode,
                'running': self._process is not None,
                'pid': self._process.pid if self._process else None,
                'last_error': self._last_error,
                'auto_ready': self._auto_ready,
                'auto_nav2_params': self._active_auto_nav2_params(),
                'auto_nav2_params_label': self._active_auto_nav2_params_label(),
            }

    def start(self, mode: str) -> dict:
        if mode not in ('manual', 'auto'):
            return {'ok': False, 'message': f'Unsupported mode: {mode}'}

        with self._lock:
            self._refresh_locked()
            if self._process and self._mode == mode:
                return {'ok': True, 'message': f'{mode} mode is already running'}
            self._stop_locked()

            try:
                command = self._command_for(mode)
            except ValueError as exc:
                self._last_error = str(exc)
                return {'ok': False, 'message': self._last_error}

            self._process = subprocess.Popen(
                ['bash', '-lc', command],
                start_new_session=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            self._mode = mode
            self._last_error = ''
            self._auto_ready = mode != 'auto'
            threading.Thread(
                target=self._relay_output,
                args=(self._process,),
                daemon=True,
            ).start()

        time.sleep(0.8)
        with self._lock:
            self._refresh_locked()
            if self._process is None:
                return {
                    'ok': False,
                    'message': self._last_error or f'{mode} launch exited during startup',
                }
            return {'ok': True, 'message': f'{mode} mode started', 'pid': self._process.pid}

    def stop(self) -> dict:
        with self._lock:
            was_running = self._process is not None
            self._stop_locked()
            return {
                'ok': True,
                'message': 'mode stopped' if was_running else 'no mode was running',
            }

    def close(self) -> None:
        with self._lock:
            self._stop_locked()

    def _command_for(self, mode: str) -> str:
        if mode == 'manual':
            workspace = self.manual_workspace
            setup_file = workspace / 'install' / 'setup.bash'
            if not setup_file.is_file():
                raise ValueError(f'Manual workspace is not built: {setup_file}')
            if not self.manual_map:
                raise ValueError('manual_map is required before starting manual mode')
            map_path = Path(self.manual_map)
            if not map_path.is_file():
                raise ValueError(f'Manual map does not exist: {map_path}')
            launch_command = (
                'ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py '
                f'map_yaml:={self._quote(str(map_path))} '
                'use_sim_time:=false start_rviz:=false'
            )
        else:
            workspace = self.auto_workspace
            setup_file = workspace / 'install' / 'setup.bash'
            if not setup_file.is_file():
                raise ValueError(f'Auto workspace is not built: {setup_file}')
            params_arg = ''
            if self.auto_nav2_params:
                params_path = Path(self.auto_nav2_params)
                if not params_path.is_file():
                    raise ValueError(f'Auto Nav2 params file does not exist: {params_path}')
                params_arg = f' nav2_params_file:={self._quote(str(params_path))}'
            launch_command = (
                'ros2 launch mansions_of_ros full_system.launch.py '
                f'open_rviz:=false seed:={self.auto_seed}{params_arg}'
            )

        return (
            'source /opt/ros/humble/setup.bash && '
            f'source {self._quote(str(setup_file))} && '
            f'exec {launch_command}'
        )

    def _stop_locked(self) -> None:
        self._refresh_locked()
        if self._process is None:
            self._mode = 'idle'
            return

        process = self._process
        try:
            os.killpg(process.pid, signal.SIGINT)
            process.wait(timeout=12)
        except ProcessLookupError:
            pass
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=2)
        finally:
            self._process = None
            self._mode = 'idle'
            self._auto_ready = False

    def _refresh_locked(self) -> None:
        if self._process is None:
            return
        return_code = self._process.poll()
        if return_code is not None:
            self._last_error = f'{self._mode} launch exited with code {return_code}'
            self._process = None
            self._mode = 'idle'
            self._auto_ready = False

    def _relay_output(self, process: subprocess.Popen) -> None:
        if process.stdout is None:
            return
        for line in process.stdout:
            print(line, end='', flush=True)
            if 'initialpose 발행 완료' in line:
                with self._lock:
                    if self._process is process and self._mode == 'auto':
                        self._auto_ready = True

    def _active_auto_nav2_params(self) -> str:
        return self.auto_nav2_params or str(self.default_auto_nav2_params)

    def _active_auto_nav2_params_label(self) -> str:
        return Path(self._active_auto_nav2_params()).name

    @staticmethod
    def _quote(value: str) -> str:
        return "'" + value.replace("'", "'\"'\"'") + "'"
